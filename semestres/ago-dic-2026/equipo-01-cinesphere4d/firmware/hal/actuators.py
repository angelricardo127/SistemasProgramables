# ============================================
# Proyecto:  cineSphere4D
# Archivo:   hal/actuators.py
# Objetivo:  Agrupar todas las salidas (ventiladores, paso a paso, servo, difusores) en un solo objeto
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
import json
import time

import config
from hal.fans import Fans
from hal.humidifiers import Humidifiers
from hal.servo import Servo
from hal.stepper import Stepper

POSITION_FILE = "posicion.json"     # dónde se quedaron el motor y el servo (sobrevive a apagar el ESP32)
SAVE_EVERY_MS = 1000  # cada cuánto se revisa si hay que guardar la posición (cuida la flash)


class Actuators:
    """Reúne ventiladores, paso a paso, servo y difusores; guarda la posición del motor y del servo en la flash."""

    def __init__(self):
        """Crea los actuadores y recupera de posicion.json dónde se quedaron el motor y el servo."""
        saved = self._load_position()
        self.fans = Fans()
        self.stepper = Stepper()
        self.servo = Servo(saved.get("servo"))
        self.humidifiers = Humidifiers()
        self.fan_power = 0          # potencia del último bloque de ventilador
        # El motor no tiene sensor: su posición se cuenta en pasos y se guarda al detenerse
        self.stepper.steps = int(saved.get("steps", 0))
        self.stepper.phase = int(saved.get("phase", 0)) % len(self.stepper.sequence)
        self._saved = (self.stepper.steps, self.servo.angle)
        self._last_check = time.ticks_ms()
        if self.stepper.steps:
            print("Motor: posición recuperada %d° (punta izquierda = 0°)" % self.stepper.degrees())

    # ------------------------------------------------------------ posición guardada
    @staticmethod
    def _load_position():
        """Lee posicion.json; devuelve {} si no existe o está dañado."""
        try:
            with open(POSITION_FILE) as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_position(self, force=False):
        """Guarda la posición en la flash cuando el motor está quieto y cambió (se llama en el bucle de control)."""
        now = time.ticks_ms()
        if not force and time.ticks_diff(now, self._last_check) < SAVE_EVERY_MS:
            return
        self._last_check = now
        if self.stepper.is_moving():
            return
        state = (self.stepper.steps, self.servo.angle)
        if state == self._saved and not force:
            return
        try:
            with open(POSITION_FILE, "w") as f:
                json.dump({"steps": state[0], "phase": self.stepper.phase, "servo": state[1]}, f)
            self._saved = state
        except OSError as e:
            print("No se pudo guardar la posición:", e)

    def set_fan_effect(self, direction, power, remaining_s=0.0, key=None, travel_deg=None):
        """Efecto "Mover ventilador": el paso a paso mueve los ventiladores y el MOSFET fija su potencia.

        remaining_s = segundos que le quedan al bloque; el paso a paso ajusta su velocidad para llegar
        a sus grados justo al terminar (key distingue bloques seguidos iguales). Los ventiladores siguen encendidos mientras el motor gire
        (STEPPER_FINISH_SWEEP) y se apagan cuando se detiene. Se llama cada CONTROL_PERIOD_MS.
        """
        if direction is None or power <= 0:
            self.stepper.set_motion(None)
            if self.stepper.is_moving() and not self.stepper.homing:
                self.fans.set_power(self.fan_power)
            else:
                self.fans.off()
        else:
            self.stepper.set_motion(direction, remaining_s, key, travel_deg)
            self.fan_power = power
            self.fans.set_power(power)

    def all_off(self, servo_rest=True, home=False):
        """Apaga ventiladores y difusores y detiene el motor.

        servo_rest=True lleva el servo a reposo; home=True estaciona el motor en la punta izquierda.
        """
        self.stepper.stop()        # pausa/detener: sin terminar el recorrido
        if home and getattr(config, "STEPPER_HOME_ON_STOP", True):
            self.stepper.home()    # detener / fin de la secuencia: se estaciona en la punta izquierda
        self.set_fan_effect(None, 0)
        self.humidifiers.off()
        if servo_rest:
            self.servo.rest()

    def snapshot(self):
        """Estado actual de todas las salidas para la orden "status"."""
        return {
            "fans_power": self.fans.power,
            "stepper": {"dir": self.stepper.direction, "steps": self.stepper.steps,
                        "degrees": self.stepper.degrees(), "moving": self.stepper.is_moving(),
                        "target": round(self.stepper.target * 360 / self.stepper.per_rev)},
            "servo": self.servo.angle,
            "diffusers": list(self.humidifiers.states),
        }
