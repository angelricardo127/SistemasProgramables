# ============================================
# Proyecto:  cineSphere4D
# Archivo:   cam/cam_link.py
# Objetivo:  Enlace UART ESP32 <-> ESP32-CAM (UART2, GPIO16/17): manda la red WiFi a la cámara y guarda su estado e IP
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Protocolo: una línea JSON por mensaje terminada en "\n" (ver firmware/esp32cam/main.py).
#   ESP32 -> CAM  {"cmd": "status"}  |  {"cmd": "wifi", "ssid": "...", "password": "..."}
#   CAM -> ESP32  {"type": "status", "wifi": "connected", "ssid": "...", "ip": "...", ...}
# La cámara manda su estado cada 5 s; si deja de hacerlo se marca como "sin enlace".
#
import json
import time

from machine import UART

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

import config

LINK_TIMEOUT_MS = 12000     # sin mensajes de la cámara en este tiempo = enlace perdido
MAX_LINE = 1024  # bytes máximos de una línea; si se pasa se descarta (ruido)


class CamLink:
    """Enlace UART con la ESP32-CAM: le manda órdenes y guarda el último estado que reporta."""

    def __init__(self):
        """Abre el UART CAM_UART_ID con los pines y la velocidad de config.py."""
        self.uart = UART(config.CAM_UART_ID, baudrate=config.CAM_BAUDRATE,
                         tx=config.CAM_TX_PIN, rx=config.CAM_RX_PIN)
        self.buffer = b""
        self.last = {}          # último estado recibido de la cámara
        self.last_ms = None

    # ------------------------------------------------------------ envío
    def send(self, message):
        """Manda un mensaje como una línea JSON terminada en "\n"."""
        self.uart.write(json.dumps(message).encode() + b"\n")

    def request_status(self):
        """Pide a la cámara que mande su estado."""
        self.send({"cmd": "status"})

    def set_wifi(self, ssid, password):
        """Manda la red a la cámara (ella la guarda y se reconecta). No se imprime la contraseña."""
        self.send({"cmd": "wifi", "ssid": ssid, "password": password})
        print("CAM: red WiFi enviada: %s" % (ssid or "(olvidar red)"))

    # ------------------------------------------------------------ recepción
    def linked(self):
        """True si la cámara mandó algo en los últimos LINK_TIMEOUT_MS."""
        return self.last_ms is not None and time.ticks_diff(time.ticks_ms(), self.last_ms) < LINK_TIMEOUT_MS

    def info(self):
        """Estado de la cámara en campos planos, para la orden "status" de la interfaz."""
        last = self.last if self.linked() else {}
        return {"cam_link": self.linked(),
                "cam_wifi": last.get("wifi", "unknown"),
                "cam_ssid": last.get("ssid", ""),
                "cam_ip": last.get("ip", ""),
                "cam_rssi": last.get("rssi"),
                "cam_camera": last.get("camera", False),
                "cam_error": last.get("error", ""),
                "cam_clients": last.get("clients", 0)}

    async def run(self):
        """Tarea asíncrona: lee el UART, separa las líneas y procesa cada mensaje."""
        print("CAM: enlace UART%d TX=GPIO%d RX=GPIO%d" % (config.CAM_UART_ID, config.CAM_TX_PIN, config.CAM_RX_PIN))
        self.request_status()
        while True:
            n = self.uart.any()
            if n:
                self.buffer += self.uart.read(n)
                while b"\n" in self.buffer:
                    line, self.buffer = self.buffer.split(b"\n", 1)
                    self._handle(line)
                if len(self.buffer) > MAX_LINE:
                    self.buffer = b""
            await asyncio.sleep_ms(50)

    def _handle(self, line):
        """Procesa una línea JSON de la cámara (estado o error)."""
        try:
            msg = json.loads(line.strip())
        except ValueError:
            return                    # ruido en la línea (p. ej. al arrancar la cámara)
        if not isinstance(msg, dict):
            return
        if msg.get("type") == "status":
            old = (self.last.get("wifi"), self.last.get("ip"))
            self.last = msg
            self.last_ms = time.ticks_ms()
            if (msg.get("wifi"), msg.get("ip")) != old:
                print("CAM: WiFi %s %s %s" % (msg.get("wifi"), msg.get("ssid", ""), msg.get("ip", "")))
        elif msg.get("type") == "error":
            print("CAM: error:", msg.get("error"))
