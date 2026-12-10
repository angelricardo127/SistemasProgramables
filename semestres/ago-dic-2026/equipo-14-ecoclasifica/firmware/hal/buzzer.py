# ============================================
# Proyecto:  EcoClasifica
# Archivo:   hal/buzzer.py
# Objetivo:  Buzzer activo con lógica configurable.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

from machine import Pin
import config


class Buzzer:
    def __init__(self):
        self._pin = Pin(config.PIN_BUZZER, Pin.OUT)
        self.apagar()

    def encender(self):
        self._pin.value(0 if config.BUZZER_ACTIVO_BAJO else 1)

    def apagar(self):
        self._pin.value(1 if config.BUZZER_ACTIVO_BAJO else 0)
