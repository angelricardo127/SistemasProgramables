# ============================================
# Proyecto:  cineSphere4D
# Archivo:   hal/status_led.py
# Objetivo:  Indicar con el LED de la placa que el ESP32 está listo o atendiendo una petición
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
from machine import Pin

import config


class StatusLed:
    """LED azul de la placa (GPIO2).
    Bluetooth: parpadea = esperando a la interfaz; fijo = interfaz conectada con PIN.
    WiFi: encendido = listo; se apaga un instante mientras atiende una petición."""

    def __init__(self):
        """Configura LED_PIN como salida apagada (sin LED si LED_PIN es None)."""
        self.pin = Pin(config.LED_PIN, Pin.OUT, value=0) if config.LED_PIN is not None else None

    def on(self):
        """Enciende el LED."""
        if self.pin:
            self.pin.value(1)

    def off(self):
        """Apaga el LED."""
        if self.pin:
            self.pin.value(0)
