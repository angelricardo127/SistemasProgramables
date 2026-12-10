# ============================================
# Proyecto:  cineSphere4D
# Archivo:   hal/humidifiers.py
# Objetivo:  Encender y apagar los 4 humidificadores ACEBOTT (difusores) como si se presionara su botón
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# El humidificador ACEBOTT (QB062/QB078) se maneja como su botón. Probado en CineSphere: echa vapor
# MIENTRAS el pin S está en bajo (botón presionado) y para en alto -> HUMIDIFIER_MODE = "LEVEL" con
# HUMIDIFIER_ACTIVE_HIGH = False (es lo que está en config.py).
# Modo alternativo "PULSE" (por si otro módulo prende/apaga con cada pulso):
#   - En reposo el pin queda en ALTO (sin pulsos falsos al arrancar).
#   - Para cambiar de estado se manda un pulso BAJO de HUMIDIFIER_PULSE_MS y se lleva la cuenta del estado.
#   - Los pulsos no bloquean: set_all() se llama en cada vuelta del bucle de control y los termina a tiempo.
# Al encender el ESP32 se supone que los 4 están apagados (desconecta y conecta los humidificadores si no).
#
# Con HUMIDIFIER_MODE = "LEVEL" queda encendido mientras el pin esté activo (lo normal).
#
import time

from machine import Pin

import config

# GPIO del ESP32 clásico que no tienen salida
INPUT_ONLY = (34, 35, 36, 37, 38, 39)


class Humidifiers:
    """Los 4 difusores ACEBOTT de HUMIDIFIER_PINS, en modo nivel ("LEVEL") o pulso ("PULSE")."""

    def __init__(self):
        """Configura los pines en reposo (ignora los que sean None o solo entrada) y supone todo apagado."""
        self.pulse_mode = getattr(config, "HUMIDIFIER_MODE", "LEVEL") == "PULSE"
        self.pulse_ms = getattr(config, "HUMIDIFIER_PULSE_MS", 150)
        self.gap_ms = getattr(config, "HUMIDIFIER_GAP_MS", 400)
        if self.pulse_mode:
            idle = 1                                   # reposo en alto: el pulso es a bajo
        else:
            idle = 0 if config.HUMIDIFIER_ACTIVE_HIGH else 1
        self.pins = []
        for number, gpio in enumerate(config.HUMIDIFIER_PINS, 1):
            if gpio is None:
                print("AVISO: difusor %d desactivado en config.py" % number)
                self.pins.append(None)
            elif gpio in INPUT_ONLY:
                print("AVISO: difusor %d en GPIO%d (solo entrada); no funcionará. Cambia el pin en config.py" % (number, gpio))
                self.pins.append(None)
            else:
                self.pins.append(Pin(gpio, Pin.OUT, value=idle))
        n = len(self.pins)
        self.states = [False] * n          # lo que se pidió (encendido/apagado)
        self.actual = [False] * n          # cómo creemos que está el humidificador
        self.pulse_end = [None] * n        # ticks_ms en que termina el pulso en curso
        self.ready_at = [0] * n            # no mandar otro pulso antes de esto (el módulo necesita respiro)

    # ------------------------------------------------------------ uso
    def set(self, index, on):
        """index: 0-3 (difusor 1-4)."""
        if index < 0 or index >= len(self.pins):
            return
        self.states[index] = bool(on)
        self._service(index)

    def set_all(self, states):
        """states: lista de 4 booleanos (difusor 1-4)."""
        for i, on in enumerate(states):
            self.set(i, on)

    def off(self):
        """Apaga los 4 difusores."""
        self.set_all([False] * len(self.pins))

    def resync(self, index, is_on):
        """Corrige la cuenta sin mandar pulso (si un humidificador quedó al revés)."""
        if 0 <= index < len(self.actual):
            self.actual[index] = bool(is_on)
            self.states[index] = bool(is_on)

    # ------------------------------------------------------------ interno
    def _service(self, i):
        """Lleva el pin del difusor i al estado pedido (nivel directo, o pulso sin bloquear en modo PULSE)."""
        pin = self.pins[i]
        if pin is None:
            self.actual[i] = self.states[i]
            return
        if not self.pulse_mode:
            if self.actual[i] != self.states[i]:
                self.actual[i] = self.states[i]
                level = self.states[i] if config.HUMIDIFIER_ACTIVE_HIGH else not self.states[i]
                pin.value(1 if level else 0)
            return
        now = time.ticks_ms()
        if self.pulse_end[i] is not None:                 # termina el pulso en curso
            if time.ticks_diff(now, self.pulse_end[i]) >= 0:
                pin.value(1)
                self.pulse_end[i] = None
                self.ready_at[i] = time.ticks_add(now, self.gap_ms)
            return
        if self.actual[i] != self.states[i] and time.ticks_diff(now, self.ready_at[i]) >= 0:
            pin.value(0)                                  # "presiona el botón"
            self.pulse_end[i] = time.ticks_add(now, self.pulse_ms)
            self.actual[i] = self.states[i]
