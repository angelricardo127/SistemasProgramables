# ============================================
# Proyecto:  cineSphere4D
# Archivo:   net/ble_server.py
# Objetivo:  Servidor Bluetooth Low Energy con PIN que recibe en JSON las órdenes de la interfaz (modo BLE)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
#  Servicio "UART" de Nordic (NUS), el estándar de facto para mandar texto por BLE:
#    servicio  6E400001-B5A3-F393-E0A9-E50E24DCCA9E
#    RX        6E400002-...  la PC escribe aquí
#    TX        6E400003-...  el ESP32 responde aquí (notificaciones)
#
#  Protocolo: una línea JSON por mensaje terminada en "\n" (puede llegar en varios paquetes).
#    PC  -> {"cmd": "auth", "pin": "4321"}
#    ESP -> {"ok": true, "auth": true}
#    PC  -> {"cmd": "status"}  |  {"cmd": "sequence", "data": {...}}  |  {"cmd": "play", "data": {"time": 3.5}} ...
#    ESP -> la misma respuesta JSON que daría el servidor HTTP
#
#  Sin el PIN correcto el ESP32 no ejecuta ninguna orden; tras BLE_MAX_PIN_TRIES fallos corta la conexión.
#
import json

import bluetooth
from micropython import const

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

import config

_IRQ_CENTRAL_CONNECT = const(1)  # una PC se conectó
_IRQ_CENTRAL_DISCONNECT = const(2)  # una PC se desconectó
_IRQ_GATTS_WRITE = const(3)  # la PC escribió en la característica RX
_IRQ_MTU_EXCHANGED = const(21)  # se negoció el tamaño de paquete (MTU)

_FLAG_READ = const(0x0002)  # la característica se puede leer
_FLAG_WRITE_NO_RESPONSE = const(0x0004)  # se puede escribir sin confirmación
_FLAG_WRITE = const(0x0008)  # se puede escribir con confirmación
_FLAG_NOTIFY = const(0x0010)  # el ESP32 puede mandar notificaciones

_SERVICE_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")  # servicio UART de Nordic
_RX_UUID = bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")  # la PC escribe aquí
_TX_UUID = bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E")  # el ESP32 responde aquí

_SERVICE = (
    _SERVICE_UUID,
    (
        (_TX_UUID, _FLAG_READ | _FLAG_NOTIFY),
        (_RX_UUID, _FLAG_WRITE | _FLAG_WRITE_NO_RESPONSE),
    ),
)

MAX_LINE = 40 * 1024      # una secuencia muy grande no debe agotar la RAM
_ADV_INTERVAL_US = 100000  # µs entre anuncios BLE (100 ms)


def _adv_field(kind, value):
    """Un campo del anuncio BLE: longitud, tipo y valor."""
    return bytes((len(value) + 1, kind)) + value


class BleServer:
    """Servidor BLE con el servicio UART de Nordic; exige el PIN antes de aceptar órdenes."""

    def __init__(self, commands, led=None, name=config.BLE_NAME, pin=config.BLE_PIN):
        """commands: CommandHandler; led: StatusLed o None; name y pin: nombre BLE y PIN de config.py."""
        self.commands = commands      # CommandHandler (commands.py)
        self.led = led
        self.name = name
        self.pin = str(pin)
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        try:
            self.ble.config(gap_name=name, mtu=config.BLE_MTU)
        except (ValueError, OSError):
            self.ble.config(gap_name=name)
        self.ble.irq(self._irq)
        ((self.tx_handle, self.rx_handle),) = self.ble.gatts_register_services((_SERVICE,))
        self.ble.gatts_set_buffer(self.rx_handle, config.BLE_RX_BUFFER)
        self.clients = {}     # conn_handle -> {"buf": bytearray, "auth": bool, "fails": int, "mtu": int}
        self.flag = asyncio.ThreadSafeFlag()
        # Anuncio: flags + nombre; el UUID del servicio va en la respuesta de escaneo (no cabe todo en 31 bytes)
        self.adv = _adv_field(0x01, b"\x06") + _adv_field(0x09, name.encode())
        self.resp = _adv_field(0x07, bytes(_SERVICE_UUID))
        self.address = ":".join("%02X" % b for b in self.ble.config("mac")[1])

    # ------------------------------------------------------------ anuncio
    def advertise(self):
        """Empieza (o reanuda) el anuncio para que la PC encuentre el ESP32."""
        self.ble.gap_advertise(_ADV_INTERVAL_US, adv_data=self.adv, resp_data=self.resp)

    def start(self):
        """Anuncia el dispositivo y arranca las tareas del LED y de procesamiento de órdenes."""
        self.advertise()
        print("Bluetooth activo: '%s' (%s), PIN %s" % (self.name, self.address, self.pin))
        if self.led:
            asyncio.create_task(self._blink())
        return asyncio.create_task(self._worker())

    async def _blink(self):
        """LED azul: parpadea esperando a la interfaz; fijo cuando hay una PC conectada con el PIN correcto."""
        lit = False
        while True:
            linked = any(c["auth"] for c in self.clients.values())
            lit = True if linked else not lit
            if lit:
                self.led.on()
            else:
                self.led.off()
            await asyncio.sleep_ms(500)

    # ------------------------------------------------------------ eventos BLE (interrupción)
    def _irq(self, event, data):
        """Interrupción BLE: conexión, desconexión, datos recibidos y MTU negociado."""
        if event == _IRQ_CENTRAL_CONNECT:
            conn, _, _ = data
            self.clients[conn] = {"buf": bytearray(), "auth": False, "fails": 0, "mtu": 23}
            print("BLE: PC conectada (%d)" % conn)
        elif event == _IRQ_CENTRAL_DISCONNECT:
            conn, _, _ = data
            self.clients.pop(conn, None)
            print("BLE: PC desconectada (%d)" % conn)
            if config.BLE_STOP_ON_DISCONNECT and not self.clients:
                self.commands.handle("stop", None)     # sin interfaz conectada no se deja nada encendido
            self.advertise()
        elif event == _IRQ_GATTS_WRITE:
            conn, handle = data
            client = self.clients.get(conn)
            if client is not None and handle == self.rx_handle:
                client["buf"] += self.ble.gatts_read(self.rx_handle)
                self.flag.set()
        elif event == _IRQ_MTU_EXCHANGED:
            conn, mtu = data
            if conn in self.clients:
                self.clients[conn]["mtu"] = mtu

    # ------------------------------------------------------------ procesamiento (tarea asyncio)
    async def _worker(self):
        """Tarea asíncrona: separa las líneas recibidas de cada PC y las procesa fuera de la interrupción."""
        while True:
            await self.flag.wait()
            for conn in list(self.clients):
                client = self.clients.get(conn)
                while client is not None and b"\n" in client["buf"]:
                    buf = client["buf"]
                    cut = buf.index(b"\n")
                    line = bytes(buf[:cut])
                    buf[:cut + 1] = b""     # en el mismo objeto: la interrupción puede seguir añadiendo
                    await self._process(conn, client, line)
                    client = self.clients.get(conn)
                if client is not None and len(client["buf"]) > MAX_LINE:
                    client["buf"][:] = b""
                    await self._send(conn, {"ok": False, "error": "mensaje demasiado grande"})

    async def _process(self, conn, client, line):
        """Atiende una línea JSON: valida el PIN y, ya autenticada, pasa la orden a commands."""
        line = line.strip()
        if not line:
            return
        try:
            msg = json.loads(line)
            cmd = msg.get("cmd")
        except (ValueError, AttributeError):
            await self._send(conn, {"ok": False, "error": "JSON inválido"})
            return

        if config.BLE_DEBUG and cmd != "status":
            print("BLE <- %s (%d bytes)" % (cmd, len(line)))

        if cmd == "auth":
            if str(msg.get("pin", "")) == self.pin:
                client["auth"] = True
                client["fails"] = 0
                await self._send(conn, {"ok": True, "auth": True, "device": self.name})
            else:
                client["fails"] += 1
                await self._send(conn, {"ok": False, "auth": False, "error": "PIN incorrecto"})
                if client["fails"] >= config.BLE_MAX_PIN_TRIES:
                    print("BLE: demasiados PIN incorrectos, se corta la conexión")
                    self._disconnect(conn)
            return

        if not client["auth"]:
            await self._send(conn, {"ok": False, "auth": False, "error": "PIN requerido"})
            return

        try:
            code, payload = self.commands.handle(cmd, msg.get("data"))
        except Exception as e:
            code, payload = 500, {"ok": False, "error": str(e)}
        payload["code"] = code
        await self._send(conn, payload)

    async def _send(self, conn, payload):
        """Manda la respuesta JSON en notificaciones del tamaño del MTU, reintentando si la cola está llena."""
        data = json.dumps(payload).encode() + b"\n"
        client = self.clients.get(conn)
        size = max(20, (client["mtu"] if client else 23) - 3)
        for i in range(0, len(data), size):
            chunk = data[i:i + size]
            for _ in range(50):
                if conn not in self.clients:
                    return
                try:
                    self.ble.gatts_notify(conn, self.tx_handle, chunk)
                    break
                except OSError as e:
                    error = e
                    await asyncio.sleep_ms(10)     # cola de envío llena: reintenta
            else:
                print("BLE: no se pudo enviar la respuesta:", error)
                return
            await asyncio.sleep_ms(0)

    def _disconnect(self, conn):
        """Corta la conexión con una PC."""
        try:
            self.ble.gap_disconnect(conn)
        except OSError:
            pass
