# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba5_motor.py
# Objetivo: Prueba 5: motor TT de billetes con el L298N (IN1=18, IN2=19, ENA=21).
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from hal.dispositivos import MotorTraccion

motor = MotorTraccion(pin_in1=18, pin_in2=19, pin_ena=21)
print("Sin billete. 1) Debe JALAR hacia adentro 1 s.")
motor.arrastrar_billete()
time.sleep(1)
motor.detener()
time.sleep(1)
print("2) Debe EXPULSAR hacia afuera 1 s.")
motor.expulsar_billete()
time.sleep(1)
motor.detener()
print("Si giró al revés, intercambia los 2 cables del motor en OUT1/OUT2.")
print("Si no giró: jumper de ENA quitado, ENA en D21, +12V y +5V del L298N a 5 V, GND común.")
