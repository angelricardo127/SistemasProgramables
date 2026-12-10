# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: actuadores.py
# Objetivo: Realiza las operaciones de los actuadores
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================
import time
from machine import Pin, PWM

ANGULO_CERRADO = 90
ANGULO_ABIERTO = 0
TIEMPO_APERTURA_S = 0.5


class GestorActuadores:
    def __init__(self, pin_servo=4, pin_buzzer=25):
        self.servo = PWM(Pin(pin_servo), freq=50)
        self.buzzer = PWM(Pin(pin_buzzer), freq=2000, duty=0)
        self.estado_buzzer = False
        self.set_angulo(ANGULO_CERRADO)

    def set_angulo(self, ang):
        ang = max(0, min(180, ang))
        duty = int(26 + (ang / 180.0) * 97)
        self.servo.duty(duty)
        time.sleep(0.35)
        self.servo.duty(0)

    def encender_alerta(self):
        self.estado_buzzer = True
        self.buzzer.duty(512)

    def apagar_alerta(self):
        self.estado_buzzer = False
        self.buzzer.duty(0)

    def soltar_premio(self):
        print(">>> Abriendo compuerta del premio...")
        self.set_angulo(ANGULO_ABIERTO)
        time.sleep(TIEMPO_APERTURA_S)
        self.set_angulo(ANGULO_CERRADO)