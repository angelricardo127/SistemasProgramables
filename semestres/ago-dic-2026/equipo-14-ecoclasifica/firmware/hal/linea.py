# ============================================
# Proyecto:  EcoClasifica
# Archivo:   hal/linea.py
# Objetivo:  Seguidor de línea IR digital con antirrebote (borde del hueco = referencia de cero).
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

from machine import Pin
import config


class SeguidorLinea:
    def __init__(self):
        self._pin = Pin(config.PIN_LINEA, Pin.IN)
        self._estable = self._pin.value()
        self._cand = self._estable
        self._cuenta = 0

    def crudo(self):
        return self._pin.value()

    def hay_tapa(self):
        """Lectura estable: True si ve la tapa blanca, False si ve el hueco."""
        return self._estable == config.LINEA_VALOR_TAPA

    def actualizar(self):
        """Llamar cada vuelta. Regresa True solo cuando la lectura estable cambió."""
        v = self._pin.value()
        if v == self._estable:
            self._cuenta = 0
            self._cand = v
            return False
        if v == self._cand:
            self._cuenta += 1
        else:
            self._cand = v
            self._cuenta = 1
        if self._cuenta >= config.LINEA_MUESTRAS:
            self._estable = v
            self._cuenta = 0
            return True
        return False
