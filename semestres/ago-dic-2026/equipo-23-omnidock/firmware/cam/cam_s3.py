# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  cam_s3.py
# Objetivo: Servidor de video continuo (/stream) ultra-rápido con empaquetado
#           nativo @micropython.viper (15-28 FPS) y captura 160x120 (/capture)
#           para la ESP32-S3 CAM (GC0308).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

import gc
import select
import socket
import struct
import time
import machine
import micropython
import network
from machine import Pin
import config

from camera import Camera, FrameSize, PixelFormat

try:
    from camera import GrabMode
except ImportError:
    GrabMode = None

try:
    machine.freq(240000000)
except Exception:
    pass

PUERTO = 80
XCLK_HZ = 20000000
BUFFERS = 2
ESPEJO = False
VOLTEAR = False

# /stream envía 80x60 RGB565 (9.6 KB por cuadro = 4 veces menos paquetes Wi-Fi
# que 38.4 KB, subiendo de ~2.5 FPS a ~18-25 FPS).
# /capture sigue entregando 160x120 completo (38.4 KB) para la IA.
ANCHO_CAP, ALTO_CAP = 160, 120
ANCHO_STR, ALTO_STR = 80, 60
BYTES_STR = ANCHO_STR * ALTO_STR * 2

MAX_CLIENTES = 4
SEGUNDOS_LOG = 5
TIMEOUT_MS = 8000
TIMEOUT_ENVIO = 1.5

PIN_LED_CAM = getattr(config, "PIN_LED_CAM", 14)
led_cam = Pin(PIN_LED_CAM, Pin.OUT, value=1) if PIN_LED_CAM is not None else None

# Buffer único pre-asignado: [4 bytes de tamaño (9600)][9600 bytes de píxeles]
# Al ir juntos en un solo bytearray, el encabezado de 4 bytes y los píxeles
# salen en el MISMO paquete TCP, evitando el freno de 200 ms de Delayed-ACK en Windows.
_BUF_STREAM = bytearray(4 + BYTES_STR)
_BUF_STREAM[0:4] = struct.pack("<I", BYTES_STR)


@micropython.viper
def _empacar_stream(src: ptr16, dst: ptr16):
    """Submuestrea 160x120 a 80x60 en código máquina nativo de 240 MHz (~0.15 ms)."""
    k: int = 2  # salta los primeros 4 bytes (2 uint16) del encabezado
    for y in range(0, 120, 2):
        fila: int = y * 160
        for x in range(0, 160, 2):
            dst[k] = src[fila + x]
            k += 1


def _liberar(cam):
    try:
        cam.
        
        free_buffer()
    except Exception:
        pass


def _optimizar_socket(sock):
    try:
        opcion = getattr(socket, "TCP_NODELAY", None)
        nivel = getattr(socket, "IPPROTO_TCP", None)
        if opcion is not None and nivel is not None:
            sock.setsockopt(nivel, opcion, 1)
    except Exception:
        pass


def _desactivar_ahorro_wifi(wlan):
    try:
        wlan.config(pm=getattr(wlan, "PM_NONE", 0))
    except Exception:
        try:
            wlan.config(pm=0)
        except Exception:
            pass


def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(False)
    time.sleep(0.4)
    wlan.active(True)
    _desactivar_ahorro_wifi(wlan)

    redes = getattr(config, "REDES", [
        {
            "ssid": getattr(config, "WIFI_SSID", ""),
            "pass": getattr(config, "WIFI_PASS", ""),
            "broker": getattr(config, "MQTT_BROKER", ""),
        }
    ])

    for red in redes:
        ssid = red["ssid"]
        clave = red["pass"]
        broker = red.get("broker", "")
        print("[CAM WIFI] Probando conexión a:", ssid)
        wlan.connect(ssid, clave)
        intentos = 0
        while not wlan.isconnected() and intentos < 20:
            time.sleep(0.4)
            intentos += 1
        if wlan.isconnected():
            _desactivar_ahorro_wifi(wlan)
            ip = wlan.ifconfig()[0]
            print("[CAM WIFI] Conectado a", ssid, "| IP:", ip, "| Broker:", broker)
            return ip
        print("[CAM WIFI] No conectó a", ssid, "-> pasando a la siguiente red...")
        try:
            wlan.disconnect()
        except Exception:
            pass
        time.sleep(0.2)

    machine.reset()


def iniciar_camara():
    opciones = {
        "frame_size": FrameSize.QQVGA,
        "pixel_format": PixelFormat.RGB565,
        "xclk_freq": XCLK_HZ,
        "fb_count": BUFFERS,
        "init": False,
    }
    if GrabMode is not None:
        opciones["grab_mode"] = GrabMode.LATEST

    for intento in range(3):
        cam = None
        try:
            try:
                cam = Camera(**opciones)
            except Exception:
                cam = Camera(
                    frame_size=FrameSize.QQVGA,
                    pixel_format=PixelFormat.RGB565,
                    xclk_freq=XCLK_HZ,
                    init=False,
                )
            cam.init()
            try:
                cam.hmirror = ESPEJO
                cam.vflip = VOLTEAR
            except Exception:
                pass

            for _ in range(3):
                img = cam.capture()
                _liberar(cam)
                if img and len(img) > 0:
                    print("[CAM] Cámara lista: captura 160x120 / stream rápido 80x60 (rgb565)")
                    return cam
                time.sleep_ms(60)
            cam.deinit()
        except Exception as e:
            print("[CAM] Reintentando iniciar sensor (%d/3): %s" % (intento + 1, e))
            if cam:
                try:
                    cam.deinit()
                except Exception:
                    pass
            time.sleep(0.5)

    raise OSError("La cámara no entrega imágenes. Revisa el cable plano.")


_PLANTILLA = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>OmniDock · Cámara en vivo</title>
<style>
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; }
  body {
    background: #080a0e; color: #e8edf2;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    display: grid; place-items: center; padding: 14px;
  }
  .envoltura { width: min(96vw, 860px); display: grid; gap: 10px; }
  .barra { display: flex; align-items: baseline; justify-content: space-between; }
  .titulo { font-size: 13px; letter-spacing: .18em; text-transform: uppercase; color: #7d8b99; }
  #marco {
    position: relative; background: #000; border: 1px solid #1e2630;
    border-radius: 12px; overflow: hidden;
  }
  canvas {
    display: block; width: 100%; height: auto;
    background: #000; aspect-ratio: @W@ / @H@;
    image-rendering: auto;
  }
  #estado {
    position: absolute; inset: 0; display: grid; place-items: center;
    background: rgba(6,8,11,.74); font-size: 15px; color: #c8d4e0;
  }
  #estado.oculto { display: none; }
  #datos {
    position: absolute; left: 10px; bottom: 10px; display: flex; gap: 6px;
    font-size: 12px; font-variant-numeric: tabular-nums;
  }
  #datos span {
    background: rgba(8,10,14,.75); border: 1px solid rgba(255,255,255,.12);
    padding: 3px 9px; border-radius: 999px;
  }
</style>
</head>
<body>
  <div class="envoltura">
    <div class="barra">
      <div class="titulo">OmniDock · ESP32-S3 Cámara en vivo</div>
      <div style="font-size:12px;color:#55616e">Stream @W@x@H@ | Captura IA 160x120</div>
    </div>
    <div id="marco">
      <canvas id="lienzo" width="@W@" height="@H@"></canvas>
      <div id="estado"><span id="textoEstado">Conectando...</span></div>
      <div id="datos">
        <span id="fps">0 fps</span>
        <span id="tasa">0 kbit/s</span>
      </div>
    </div>
  </div>
<script>
"use strict";
const ANCHO = @W@, ALTO = @H@, BYTES_FRAME = ANCHO * ALTO * 2;
const lienzo = document.getElementById("lienzo");
const ctx = lienzo.getContext("2d", { alpha: false, desynchronized: true });
const cajaEstado = document.getElementById("estado");
const textoEstado = document.getElementById("textoEstado");
const elFps = document.getElementById("fps");
const elTasa = document.getElementById("tasa");

const imagen = ctx.createImageData(ANCHO, ALTO);
const pixeles = new Uint32Array(imagen.data.buffer);
const TABLA = new Uint32Array(65536);
for (let v = 0; v < 65536; v++) {
  const r5 = (v >> 11) & 0x1f, g6 = (v >> 5) & 0x3f, b5 = v & 0x1f;
  const r8 = (r5 << 3) | (r5 >> 2), g8 = (g6 << 2) | (g6 >> 4), b8 = (b5 << 3) | (b5 >> 2);
  TABLA[v] = 0xff000000 | (b8 << 16) | (g8 << 8) | r8;
}

let pendiente = false;
function solicitarDibujo() {
  if (!pendiente) {
    pendiente = true;
    requestAnimationFrame(() => {
      pendiente = false;
      ctx.putImageData(imagen, 0, 0);
    });
  }
}

let cuentaFrames = 0, bytesVentana = 0, tVentana = performance.now();
function medir(largo) {
  cuentaFrames++;
  bytesVentana += largo;
  const ahora = performance.now();
  const dt = ahora - tVentana;
  if (dt >= 500) {
    elFps.textContent = (cuentaFrames * 1000 / dt).toFixed(1) + " fps";
    elTasa.textContent = (bytesVentana * 8 / dt).toFixed(0) + " kbit/s";
    cuentaFrames = 0;
    bytesVentana = 0;
    tVentana = ahora;
  }
}

async function procesarFlujo(lector) {
  let buffer = new Uint8Array(64 * 1024);
  let inicio = 0, fin = 0, primerFrame = true;
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    if (fin + value.length > buffer.length) {
      if (inicio > 0) {
        buffer.copyWithin(0, inicio, fin);
        fin -= inicio;
        inicio = 0;
      }
      if (fin + value.length > buffer.length) {
        const nuevo = new Uint8Array(Math.max(buffer.length * 2, fin + value.length));
        nuevo.set(buffer.subarray(0, fin));
        buffer = nuevo;
      }
    }
    buffer.set(value, fin);
    fin += value.length;

    while (fin - inicio >= 4) {
      const largo = (buffer[inicio] | (buffer[inicio + 1] << 8) | (buffer[inicio + 2] << 16) | (buffer[inicio + 3] << 24)) >>> 0;
      if (largo === 0 || largo > 1024 * 1024) throw new Error("corrupto");
      if (fin - inicio - 4 < largo) break;
      const datos = inicio + 4;
      if (largo === BYTES_FRAME) {
        for (let i = 0, j = datos; i < pixeles.length; i++, j += 2) {
          pixeles[i] = TABLA[(buffer[j] << 8) | buffer[j + 1]];
        }
        solicitarDibujo();
      }
      inicio = datos + largo;
      medir(largo);
      if (primerFrame) {
        primerFrame = false;
        cajaEstado.classList.add("oculto");
      }
    }
  }
}

async function conectar() {
  cajaEstado.classList.remove("oculto");
  textoEstado.textContent = "Conectando...";
  try {
    const r = await fetch("/stream?t=" + Date.now(), { cache: "no-store" });
    if (!r.ok || !r.body) throw new Error("HTTP " + r.status);
    await procesarFlujo(r.body.getReader());
  } catch (e) {}
  setTimeout(conectar, 400);
}
conectar();
</script>
</body>
</html>
"""


def generar_pagina():
    return (_PLANTILLA
            .replace("@W@", str(ANCHO_STR))
            .replace("@H@", str(ALTO_STR)))


class Conexion:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""
        self.modo = "http"
        self.ultimo = time.ticks_ms()


class ServidorCamara:
    def __init__(self, cam, pagina):
        self.cam = cam
        self.pagina = pagina.encode()
        self.clientes = {}
        self.poller = select.poll()
        self.servidor = None
        self.frames_log = 0
        self.bytes_log = 0
        self.t_log = time.ticks_ms()

    def abrir(self, puerto):
        destino = socket.getaddrinfo("0.0.0.0", puerto)[0][-1]
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(destino)
        sock.listen(MAX_CLIENTES)
        sock.setblocking(False)
        self.poller.register(sock, select.POLLIN)
        self.servidor = sock

    def servir(self):
        while True:
            self._ciclo()
            self._red(0 if self.clientes else 5)

    def _red(self, espera):
        try:
            eventos = self.poller.poll(espera)
        except OSError:
            return
        for objeto, evento in eventos:
            if objeto is self.servidor:
                self._aceptar()
                continue
            conexion = self.clientes.get(objeto)
            if conexion is None:
                continue
            if evento & getattr(select, "POLLERR", 8) or evento & getattr(select, "POLLHUP", 16):
                self._cerrar(conexion)
            elif evento & getattr(select, "POLLIN", 1):
                self._recibir(conexion)

    def _aceptar(self):
        while len(self.clientes) < MAX_CLIENTES:
            try:
                sock, _ = self.servidor.accept()
            except OSError:
                return
            try:
                sock.settimeout(TIMEOUT_ENVIO)
            except OSError:
                pass
            _optimizar_socket(sock)
            self.clientes[sock] = Conexion(sock)
            self.poller.register(sock, select.POLLIN)

    def _recibir(self, conexion):
        try:
            datos = conexion.sock.recv(512)
        except OSError:
            self._cerrar(conexion)
            return
        if not datos:
            self._cerrar(conexion)
            return
        conexion.ultimo = time.ticks_ms()
        if conexion.modo == "http":
            conexion.buf += datos
            if b"\r\n\r\n" in conexion.buf or len(conexion.buf) > 4096:
                self._procesar(conexion)

    def _cerrar(self, conexion):
        if conexion.sock not in self.clientes:
            return
        try:
            self.poller.unregister(conexion.sock)
        except Exception:
            pass
        try:
            conexion.sock.close()
        except OSError:
            pass
        self.clientes.pop(conexion.sock, None)

    def _procesar(self, conexion):
        peticion = conexion.buf
        conexion.buf = b""
        linea = peticion.split(b"\r\n", 1)[0]
        partes = linea.split(b" ")
        ruta = partes[1] if len(partes) > 1 else b"/"
        if b"?" in ruta:
            ruta = ruta.split(b"?")[0]

        try:
            if ruta in (b"/stream", b"/video"):
                cabecera = (
                    "HTTP/1.1 200 OK\r\n"
                    "Content-Type: application/octet-stream\r\n"
                    "Cache-Control: no-store, no-cache, must-revalidate\r\n"
                    "Access-Control-Allow-Origin: *\r\n"
                    "Access-Control-Expose-Headers: X-Formato, X-Ancho, X-Alto\r\n"
                    "Connection: close\r\n"
                    "X-Ancho: %d\r\n"
                    "X-Alto: %d\r\n"
                    "X-Formato: rgb565\r\n\r\n" % (ANCHO_STR, ALTO_STR)
                ).encode()
                conexion.sock.sendall(cabecera)
                conexion.modo = "stream"
                print("[CAM] Cliente en /stream (%d activos)" % len(self.clientes))
            elif ruta in (b"/frame", b"/foto", b"/capture"):
                imagen = self.cam.capture()
                if not imagen:
                    conexion.sock.sendall(b"HTTP/1.1 503 Busy\r\nConnection: close\r\n\r\n")
                    self._cerrar(conexion)
                    return
                vista = memoryview(imagen)
                cabecera = (
                    "HTTP/1.1 200 OK\r\n"
                    "Content-Type: application/octet-stream\r\n"
                    "Cache-Control: no-store\r\n"
                    "Access-Control-Allow-Origin: *\r\n"
                    "Access-Control-Expose-Headers: X-Formato, X-Ancho, X-Alto\r\n"
                    "Connection: close\r\n"
                    "X-Ancho: %d\r\n"
                    "X-Alto: %d\r\n"
                    "X-Formato: rgb565\r\n"
                    "Content-Length: %d\r\n\r\n" % (ANCHO_CAP, ALTO_CAP, len(vista))
                ).encode()
                conexion.sock.sendall(cabecera)
                conexion.sock.sendall(vista)
                _liberar(self.cam)
                self._cerrar(conexion)
            elif ruta in (b"/", b"/ver", b"/index.html"):
                cabecera = (
                    b"HTTP/1.1 200 OK\r\n"
                    b"Content-Type: text/html; charset=utf-8\r\n"
                    b"Cache-Control: no-store\r\n"
                    b"Connection: close\r\n"
                    b"Content-Length: " + str(len(self.pagina)).encode() + b"\r\n\r\n"
                )
                conexion.sock.sendall(cabecera)
                conexion.sock.sendall(self.pagina)
                self._cerrar(conexion)
            else:
                conexion.sock.sendall(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
                self._cerrar(conexion)
        except OSError:
            _liberar(self.cam)
            self._cerrar(conexion)

    def _ciclo(self):
        ahora = time.ticks_ms()
        streamers = [c for c in self.clientes.values() if c.modo == "stream"]

        if streamers:
            try:
                imagen = self.cam.capture()
            except Exception:
                imagen = None
            if imagen:
                _empacar_stream(imagen, _BUF_STREAM)
                _liberar(self.cam)
                self.frames_log += 1
                for c in streamers:
                    try:
                        c.sock.sendall(_BUF_STREAM)
                        c.ultimo = ahora
                        self.bytes_log += len(_BUF_STREAM)
                    except OSError:
                        self._cerrar(c)

        # Cerrar sockets vacíos que el navegador abre sin mandar petición (preconnect)
        for c in list(self.clientes.values()):
            if c.modo == "http" and time.ticks_diff(ahora, c.ultimo) > 1500:
                self._cerrar(c)

        self._log(ahora)

    def _log(self, ahora):
        if time.ticks_diff(ahora, self.t_log) < SEGUNDOS_LOG * 1000:
            return
        transcurrido = time.ticks_diff(ahora, self.t_log) / 1000.0
        fps = self.frames_log / transcurrido
        kb = self.bytes_log / 1024.0 / transcurrido
        print("[CAM] %.1f fps | %.0f KB/s | %d cliente(s)" % (fps, kb, len(self.clientes)))
        self.frames_log = 0
        self.bytes_log = 0
        self.t_log = ahora
        gc.collect()


def main():
    # Pausa corta al encender en frío para que estabilicen los 3.3 V y el sensor GC0308
    time.sleep(0.8)
    ip = conectar_wifi()
    cam = iniciar_camara()
    pagina = generar_pagina()
    servidor = ServidorCamara(cam, pagina)
    servidor.abrir(PUERTO)
    print("")
    print("  Vista en vivo:  http://%s/ver" % ip)
    print("  Flujo rápido:   http://%s/stream" % ip)
    print("  Foto IA 160x120:http://%s/capture" % ip)
    print("")
    servidor.servir()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[CAM] Detenido desde Thonny.")
    except Exception as err:
        print("[CAM ERROR FATAL] Reiniciando en 3 s:", err)
        time.sleep(3)
        machine.reset()
