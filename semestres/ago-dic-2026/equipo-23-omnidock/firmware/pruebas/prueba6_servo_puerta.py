# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba6_servo_puerta.py
# Objetivo: Prueba 6: servo del seguro (GPIO 2) y reed switch de la puerta (GPIO 15).
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from machine import Pin
from hal.dispositivos import ServoSeguro

servo = ServoSeguro(pin_num=2)  # al crearlo se CIERRA
reed = Pin(15, Pin.IN, Pin.PULL_UP)
for i in range(3):
    print("ABRIR")
    servo.abrir()
    time.sleep(2)
    print("CERRAR")
    servo.cerrar()
    time.sleep(2)
print("El servo debe quedar frío: después de girar se le corta el pulso.")
print("Ahora abre y cierra la puerta (imán del reed):")
anterior = None
while True:
    v = reed.value()
    if v != anterior:
        anterior = v
        print("puerta", "ABIERTA" if v else "cerrada")
    time.sleep_ms(50)
