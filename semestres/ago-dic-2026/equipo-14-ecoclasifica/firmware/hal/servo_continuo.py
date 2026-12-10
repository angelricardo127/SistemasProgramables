# ============================================
# Proyecto:  EcoClasifica
# Archivo:   hal/servo_continuo.py
# Objetivo:  Servo MG995 de rotación continua: ida, regreso y paro por PWM.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

from machine import Pin, PWM
import config


class ServoContinuo:
    def __init__(self):
        self._pwm = PWM(Pin(config.PIN_SERVO), freq=50)
        self.detener()

    def detener(self):
        self._pwm.duty(config.SERVO_DUTY_NEUTRO)

    def ida(self):
        self._pwm.duty(config.SERVO_DUTY_IDA)

    def regreso(self):
        self._pwm.duty(config.SERVO_DUTY_REGRESO)
