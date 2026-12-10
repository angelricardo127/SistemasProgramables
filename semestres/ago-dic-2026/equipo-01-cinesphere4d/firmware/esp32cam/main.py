# ============================================
# Proyecto:  cineSphere4D
# Archivo:   esp32cam/main.py
# Objetivo:  ESP32-CAM: video MJPEG por WiFi para la IA de la PC y enlace UART con el ESP32 principal (red WiFi y estado)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
#  Video (cuando hay WiFi):
#    http://IP/        página con el video
#    http://IP/stream  video MJPEG continuo (lo usa la detección de la PC)
#    http://IP/foto    una sola foto JPEG
#  La OV3660 falla con JPEG por hardware: se captura en RGB565 y se comprime por software.
#
#  UART con el ESP32 principal: una línea JSON por mensaje terminada en "\n".
#    ESP32 -> CAM  {"cmd": "status"}
#                  {"cmd": "wifi", "ssid": "...", "password": "..."}   guarda la red y se reconecta
#                  {"cmd": "wifi", "ssid": ""}                         olvida la red
#    CAM -> ESP32  {"type": "status", "wifi": "connected", "ssid": "...", "ip": "...", "rssi": -60,
#                   "camera": true, "error": "", "clients": 0}
#  wifi: "no_config" | "connecting" | "connected" | "error". La contraseña nunca se reenvía.
#
import time

import config as cfg

print("ESP32-CAM: iniciando en %d s... (presiona Stop en Thonny para cancelar)" % cfg.BOOT_DELAY_S)
time.sleep(cfg.BOOT_DELAY_S)

import gc
import json

import machine
import network
from machine import Pin, UART

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

try:
    machine.freq(cfg.CPU_FREQ)
except Exception:
    pass

_WIFI_ERRORS = {  # códigos de wlan.status() -> mensaje para la interfaz
    201: "no se encontró la red (¿es de 2.4 GHz?)",
    202: "contraseña incorrecta",
    203: "falló la asociación con la red",
    204: "falló el saludo con la red (¿contraseña?)",
}


# ================================================================ cámara
class Cam:

    """Con la cámara encendida, el WiFi de esta placa casi no funciona (se medía 0 % de pings respondidos).
    Por eso, para el WiFi se enciende solo para tomar cada foto y se apaga antes de enviarla
    (más lento, ~1 foto/s, pero llega). Para el USB se queda encendida (más rápido)."""

    def __init__(self):
        """Prepara el codificador JPEG y prueba la cámara; si falla, guarda el error y sigue sin cámara."""
        self.cam = None
        self.enc = None
        self.error = ""
        self.disponible = False
        try:
            import jpeg
            from camera import FrameSize
            sizes = {(160, 120): FrameSize.QQVGA, (240, 176): FrameSize.HQVGA,
                     (320, 240): FrameSize.QVGA, (640, 480): FrameSize.VGA}
            self.size = sizes.get((cfg.WIDTH, cfg.HEIGHT), FrameSize.HQVGA)
            self.enc = jpeg.Encoder(pixel_format="RGB565_BE", quality=cfg.JPEG_QUALITY,
                                    width=cfg.WIDTH, height=cfg.HEIGHT)
            self._encender()
            print("Cámara OK:", self.cam.get_sensor_name())
            self.disponible = True
            if cfg.APAGAR_CAMARA_WIFI:
                self._apagar()
        except Exception as e:
            self.cam = None
            self.error = "cámara: %s" % e
            print("Cámara NO disponible:", e)

    def _encender(self):
        """Inicia la cámara en RGB565 (con 2 búferes; si falla, con 1)."""
        if self.cam is not None:
            return
        from camera import Camera, GrabMode, PixelFormat
        try:
            self.cam = Camera(pixel_format=PixelFormat.RGB565, frame_size=self.size,
                              fb_count=2, grab_mode=GrabMode.LATEST,
                              xclk_freq=cfg.XCLK_FREQ, init=False)
            self.cam.init()
            self.cam.capture()
        except Exception:
            try:
                self.cam.deinit()
            except Exception:
                pass
            self.cam = Camera(pixel_format=PixelFormat.RGB565, frame_size=self.size, fb_count=1,
                              xclk_freq=cfg.XCLK_FREQ, init=False)
            self.cam.init()
            self.cam.capture()

    def _apagar(self):
        """Apaga la cámara y libera su memoria."""
        if self.cam is not None:
            try:
                self.cam.deinit()
            except Exception:
                pass
            self.cam = None
            gc.collect()

    @property
    def ok(self):
        """True si la cámara se pudo iniciar al arrancar."""
        return self.disponible

    def rafaga(self, n):
        """Enciende la cámara una vez, toma n fotos seguidas y la apaga: rinde más el ~1 s que tarda encenderla."""
        fotos = []
        try:
            self._encender()
            for _ in range(n):
                img = self.cam.capture()
                if img:
                    fotos.append(bytes(self.enc.encode(img)))
                time.sleep_ms(cfg.RAFAGA_PAUSA_MS)
        except Exception as e:
            print("Cámara: error en la ráfaga:", e)
        if cfg.APAGAR_CAMARA_WIFI:
            self._apagar()
        return fotos

    def jpeg(self, mantener=False):
        """Una foto JPEG. mantener=True deja la cámara encendida (USB); si no, la apaga al terminar (WiFi)."""
        try:
            self._encender()
            img = self.cam.capture()
            jpg = bytes(self.enc.encode(img)) if img else None
        except Exception as e:
            print("Cámara: error al tomar la foto:", e)
            self._apagar()
            return None
        if not mantener and cfg.APAGAR_CAMARA_WIFI:
            self._apagar()
        return jpg


# ================================================================ WiFi
class Wifi:
    """Conexión WiFi en modo estación con la red guardada en WIFI_FILE; reintenta sola si se cae."""

    def __init__(self, on_change):
        """on_change() se llama cada vez que cambia el estado del WiFi."""
        self.on_change = on_change
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        try:
            self.wlan.config(pm=self.wlan.PM_NONE)     # sin ahorro de energía: menos retraso en el video
        except Exception:
            pass
        if cfg.WIFI_ONLY_BG:
            # Sin 802.11n: con la cámara encendida esta placa perdía la mayoría de los paquetes en "n"
            try:
                self.wlan.config(protocol=network.MODE_11B | network.MODE_11G)
            except Exception as e:
                print("WiFi: no se pudo limitar a 802.11b/g:", e)
        self.ssid, self.password = self._load()
        self.state = "connecting" if self.ssid else "no_config"
        self.error = ""
        self.kick = asyncio.Event()

    def _load(self):
        """Lee la red guardada; devuelve ("", "") si no hay."""
        try:
            with open(cfg.WIFI_FILE) as f:
                data = json.load(f)
            return data.get("ssid", ""), data.get("password", "")
        except (OSError, ValueError):
            return "", ""

    def configure(self, ssid, password):
        """Guarda la red nueva (o la olvida si ssid está vacío) y fuerza la reconexión."""
        self.ssid, self.password = ssid, password
        if ssid:
            with open(cfg.WIFI_FILE, "w") as f:
                json.dump({"ssid": ssid, "password": password}, f)
            print("WiFi: red nueva guardada: %s" % ssid)
        else:
            try:
                import os
                os.remove(cfg.WIFI_FILE)
            except OSError:
                pass
            print("WiFi: red olvidada")
        try:
            self.wlan.disconnect()
        except OSError:
            pass
        self.error = ""
        self._set("connecting" if ssid else "no_config")
        self.kick.set()

    def ip(self):
        """IP asignada, o "" si no está conectada."""
        return self.wlan.ifconfig()[0] if self.wlan.isconnected() else ""

    def rssi(self):
        """Intensidad de la señal en dBm, o None si no está conectada."""
        try:
            return self.wlan.status("rssi") if self.wlan.isconnected() else None
        except Exception:
            return None

    def _set(self, state):
        """Cambia el estado y avisa con on_change si es distinto."""
        if state != self.state:
            self.state = state
            if state == "connected":
                print("WiFi conectado (%s). Video en http://%s/stream" % (self.ssid, self.ip()))
            self.on_change()

    async def _pause(self, seconds):
        """Espera seconds segundos o hasta que llegue una red nueva (kick)."""
        self.kick.clear()
        try:
            await asyncio.wait_for(self.kick.wait(), seconds)
        except asyncio.TimeoutError:
            pass

    async def run(self):
        """Tarea asíncrona: se conecta, vigila la conexión y reintenta cada WIFI_RETRY_S si falla."""
        while True:
            if not self.ssid:
                self._set("no_config")
                await self._pause(3600)
                continue
            if self.wlan.isconnected():
                self._set("connected")
                await self._pause(2)              # revisa cada 2 s que siga conectada
                continue

            self._set("connecting")
            self.kick.clear()
            ssid = self.ssid
            print("WiFi: conectando a %s..." % ssid)
            try:
                self.wlan.disconnect()
            except OSError:
                pass
            try:
                self.wlan.connect(ssid, self.password)
            except OSError as e:
                self.error = str(e)
            start = time.ticks_ms()
            while (not self.wlan.isconnected() and not self.kick.is_set()
                   and time.ticks_diff(time.ticks_ms(), start) < cfg.WIFI_TIMEOUT_S * 1000):
                await asyncio.sleep_ms(250)
            if self.kick.is_set() or ssid != self.ssid:
                continue                          # llegó otra red mientras tanto
            if self.wlan.isconnected():
                self.error = ""
                self._set("connected")
            else:
                self.error = _WIFI_ERRORS.get(self.wlan.status(), "no se pudo conectar a %s" % ssid)
                print("WiFi: error:", self.error)
                self._set("error")
                await self._pause(cfg.WIFI_RETRY_S)


# ================================================================ enlace UART con el ESP32
class Link:
    """Enlace UART con el ESP32 principal: recibe la red WiFi y reporta el estado."""

    def __init__(self, wifi, cam, server):
        """wifi: Wifi; cam: Cam; server: VideoServer (para contar clientes)."""
        self.wifi = wifi
        self.cam = cam
        self.server = server
        self.uart = UART(cfg.UART_ID, baudrate=cfg.UART_BAUDRATE, tx=cfg.UART_TX_PIN, rx=cfg.UART_RX_PIN)
        self.buf = b""
        self.dirty = asyncio.Event()

    def status(self):
        """Mensaje de estado que se manda al ESP32 (WiFi, IP, señal, cámara, clientes)."""
        error = self.wifi.error if self.wifi.state == "error" else ""
        return {"type": "status", "wifi": self.wifi.state, "ssid": self.wifi.ssid, "ip": self.wifi.ip(),
                "rssi": self.wifi.rssi(), "camera": self.cam.ok, "error": error or self.cam.error,
                "clients": self.server.clients}

    def send(self, message):
        """Manda un mensaje como una línea JSON terminada en "\n"."""
        self.uart.write(json.dumps(message).encode() + b"\n")

    def changed(self):
        """Pide mandar el estado ya, sin esperar STATUS_PERIOD_S."""
        self.dirty.set()

    async def reader(self):
        """Tarea asíncrona: lee el UART y procesa cada línea completa."""
        while True:
            n = self.uart.any()
            if n:
                self.buf += self.uart.read(n)
                while b"\n" in self.buf:
                    line, self.buf = self.buf.split(b"\n", 1)
                    self._handle(line)
                if len(self.buf) > 1024:
                    self.buf = b""
            await asyncio.sleep_ms(20)

    def _handle(self, line):
        """Procesa una orden del ESP32 ("wifi" guarda la red) y responde con el estado."""
        line = line.strip()
        if not line:
            return
        try:
            msg = json.loads(line)
            cmd = msg.get("cmd")
        except (ValueError, AttributeError):
            return
        if cmd == "wifi":
            ssid = str(msg.get("ssid", "")).strip()
            password = str(msg.get("password", ""))
            if len(ssid) > 32 or len(password) > 64:
                self.send({"type": "error", "error": "nombre o contraseña demasiado largos"})
                return
            self.wifi.configure(ssid, password)
        self.changed()                            # "status", "wifi" o cualquier otra: responde con el estado

    async def reporter(self):
        """Tarea asíncrona: manda el estado cada STATUS_PERIOD_S o en cuanto cambia."""
        while True:
            self.send(self.status())
            self.dirty.clear()
            try:
                await asyncio.wait_for(self.dirty.wait(), cfg.STATUS_PERIOD_S)
            except asyncio.TimeoutError:
                pass


# ================================================================ servidor de video
SEND_TIMEOUT_S = 3            # si el WiFi no logra enviar un cuadro en este tiempo se corta ese cliente

_PAGE = (b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n"  # página HTML con el video (ruta /)
         b"<html><body style='background:#111;color:#eee;font-family:sans-serif'>"
         b"<h2>CineSphere - ESP32-CAM</h2><img src='/stream' width='640'></body></html>")


class VideoServer:
    """Servidor HTTP de video: página, /stream (MJPEG) y /foto."""

    def __init__(self, cam):
        """cam: Cam; clients cuenta los videos abiertos y turn deja solo al cliente más nuevo."""
        self.cam = cam
        self.clients = 0
        self.turn = 0

    async def start(self):
        """Escucha en HTTP_PORT en todas las interfaces."""
        await asyncio.start_server(self._handle, "0.0.0.0", cfg.HTTP_PORT)

    async def _handle(self, reader, writer):
        """Atiende una petición HTTP y manda la página, el video o una foto."""
        try:
            request = await reader.readline()
            while True:
                header = await reader.readline()
                if not header or header == b"\r\n":
                    break
            parts = request.split()
            path = parts[1] if len(parts) > 1 else b"/"
            # El envío con writer.drain() de asyncio se atoraba tras unos cuadros en el ESP32:
            # se usa el socket en modo bloqueante con sendall (como el programa original)
            # y se cede el control a las otras tareas entre cuadro y cuadro.
            sock = writer.s
            sock.setblocking(True)
            sock.settimeout(SEND_TIMEOUT_S)      # corto: un cliente que ya no responde no debe trabar todo
            if not self.cam.ok:
                sock.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\nCamara no disponible")
            elif path.startswith(b"/stream"):
                await self._stream(sock)
            elif path.startswith(b"/foto"):
                jpg = self.cam.jpeg()
                sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\n"
                             b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(jpg))
                sock.sendall(jpg)
            else:
                sock.sendall(_PAGE)
        except Exception as e:
            print("Video: conexión cerrada:", e)
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            gc.collect()

    async def _stream(self, sock):
        """Manda video MJPEG mientras este cliente sea el más reciente."""
        sock.sendall(b"HTTP/1.1 200 OK\r\n"
                     b"Content-Type: multipart/x-mixed-replace; boundary=frame\r\n"
                     b"Cache-Control: no-cache\r\nConnection: close\r\n\r\n")
        self.clients += 1
        # Un solo video a la vez (la placa no alcanza para dos): el cliente nuevo
        # (p. ej. la detección de rostros) reemplaza al anterior (p. ej. el navegador).
        self.turn += 1
        mine = self.turn
        print("Video: cliente conectado (%d)" % self.clients)
        frames, start = 0, time.ticks_ms()
        try:
            while mine == self.turn:
                fotos = self.cam.rafaga(cfg.RAFAGA_FOTOS) if cfg.APAGAR_CAMARA_WIFI else [self.cam.jpeg()]
                for jpg in fotos:
                    if not jpg or mine != self.turn:
                        continue
                    # Un solo envío por cuadro (encabezado + foto) para no esperar tres veces al WiFi
                    sock.sendall(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg)
                                 + jpg + b"\r\n")
                    frames += 1
                    await asyncio.sleep_ms(20)     # deja atender clientes nuevos, el UART y el WiFi
                if not fotos:
                    await asyncio.sleep_ms(100)
                    continue
                if frames % 100 == 0:
                    seconds = time.ticks_diff(time.ticks_ms(), start) / 1000
                    print("Video: %.1f FPS" % (100 / seconds))
                    start = time.ticks_ms()
                    gc.collect()
        finally:
            self.clients -= 1
            print("Video: cliente desconectado")


# ================================================================ video por USB
async def usb_video(cam, server):
    """Manda por el USB fotos JPEG seguidas (la PC las separa buscando FFD8...FFD9), pero SOLO mientras
    la PC las pida: el programa de la PC manda una "U" cada segundo. Sin USB conectado no se manda nada,
    porque cada envío tarda ~0.3 s y le quitaba ese tiempo al WiFi (el video por WiFi no llegaba)."""
    if not (cfg.VIDEO_USB and cam.ok):
        return
    import sys
    import select
    print("Video por USB listo: se envía cuando la PC lo pide (115200 baudios)")
    await asyncio.sleep_ms(200)
    out = sys.stdout.buffer
    entrada = select.poll()
    entrada.register(sys.stdin, select.POLLIN)
    pedido = None
    while True:
        while entrada.poll(0):
            if sys.stdin.read(1) == "U":
                pedido = time.ticks_ms()
        if pedido is None or time.ticks_diff(time.ticks_ms(), pedido) > USB_SIN_PEDIDO_MS:
            if pedido is not None and cfg.APAGAR_CAMARA_WIFI:
                cam._apagar()                     # se desconectó la PC: cámara apagada para el WiFi
            pedido = None
            await asyncio.sleep_ms(100)
            continue
        jpg = cam.jpeg(mantener=True)
        if jpg:
            out.write(jpg)
        await asyncio.sleep_ms(5)


USB_SIN_PEDIDO_MS = 3000      # sin "U" de la PC en este tiempo = no hay nadie leyendo el USB


# ================================================================ LED
async def led_task(wifi):
    """Tarea asíncrona del LED: fijo con WiFi, parpadea conectando, apagado sin red."""
    if cfg.LED_PIN is None:
        return
    led = Pin(cfg.LED_PIN, Pin.OUT, value=0)
    while True:
        if wifi.state == "connected":
            led.value(1)
        elif wifi.state == "connecting":
            led.value(not led.value())
        else:
            led.value(0)
        await asyncio.sleep_ms(300)


# ================================================================ arranque
async def main():
    """Arranque de la cámara: crea cámara, servidor de video, WiFi y enlace UART y lanza sus tareas."""
    cam = Cam()
    server = VideoServer(cam)
    holder = []
    wifi = Wifi(lambda: holder and holder[0].changed())
    link = Link(wifi, cam, server)
    holder.append(link)
    await server.start()
    print("Enlace UART con el ESP32: TX=GPIO%d RX=GPIO%d" % (cfg.UART_TX_PIN, cfg.UART_RX_PIN))
    if not wifi.ssid:
        print("Sin red WiFi guardada: mándala desde la interfaz (ventana Conexión)")
    asyncio.create_task(link.reader())
    asyncio.create_task(link.reporter())
    asyncio.create_task(led_task(wifi))
    asyncio.create_task(usb_video(cam, server))
    await wifi.run()


try:
    asyncio.run(main())
finally:
    try:
        asyncio.new_event_loop()
    except Exception:
        pass
