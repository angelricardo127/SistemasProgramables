# ============================================
# Proyecto:  cineSphere4D
# Archivo:   hal/servo.py
# Objetivo:  Girar el servo de los difusores dentro de los límites de config.py
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
import config
from hal.pwm_util import make_pwm, set_duty


class Servo:
    """Servo de los difusores en SERVO_PIN, limitado a SERVO_MIN_ANGLE-SERVO_MAX_ANGLE."""

    def __init__(self, angle=None):
        """angle: ángulo guardado en posicion.json, o None para ir a reposo."""
        self.pwm = make_pwm(config.SERVO_PIN, config.SERVO_FREQ)
        self.angle = None
        # Arranca donde se quedó (posicion.json) para no dar un salto; si no se sabe, en reposo
        if angle is None:
            self.rest()
        else:
            self.set_angle(angle)

    def set_angle(self, angle):
        """Mueve el servo al ángulo pedido (0-180° reales), convirtiéndolo al pulso PWM correspondiente."""
        angle = max(config.SERVO_MIN_ANGLE, min(config.SERVO_MAX_ANGLE, int(angle)))
        if angle == self.angle:
            return
        self.angle = angle
        # El usuario da 0-180° reales; el servo los cubre con 0-SERVO_REAL_180 de la escala de pulsos
        scaled = angle * getattr(config, "SERVO_REAL_180", 180) / 180.0
        pulse_us = config.SERVO_MIN_US + (config.SERVO_MAX_US - config.SERVO_MIN_US) * scaled / 180.0
        period_us = 1000000.0 / config.SERVO_FREQ
        set_duty(self.pwm, pulse_us / period_us)

    def rest(self):
        """Lleva el servo a SERVO_REST_ANGLE."""
        self.set_angle(config.SERVO_REST_ANGLE)
