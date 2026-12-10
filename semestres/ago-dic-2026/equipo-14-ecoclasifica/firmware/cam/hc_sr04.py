# ============================================
# Proyecto:  EcoClasifica
# Archivo:   cam/hc_sr04.py
# Objetivo:  Driver HC-SR04 con mediana de 3 lecturas y validación de rango.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

from machine import Pin, time_pulse_us
import time
import config


class HCSR04:
    def __init__(self):
        self._trig = Pin(config.PIN_TRIG, Pin.OUT, value=0)
        self._echo = Pin(config.PIN_ECHO, Pin.IN)

    def _una(self):
        self._trig.value(0)
        time.sleep_us(2)
        self._trig.value(1)
        time.sleep_us(10)
        self._trig.value(0)
        try:
            t = time_pulse_us(self._echo, 1, 30000)
        except OSError:
            return None
        if t < 0:
            return None
        d = t * 0.0343 / 2
        if d < config.DISTANCIA_MIN_CM or d > config.DISTANCIA_MAX_CM:
            return None
        return d

    def leer_cm(self):
        """Mediana de 3 lecturas válidas; None si no hay al menos 2."""
        v = []
        for _ in range(3):
            d = self._una()
            if d is not None:
                v.append(d)
            time.sleep_ms(8)
        if len(v) < 2:
            return None
        v.sort()
        return v[len(v) // 2]
