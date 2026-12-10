# ============================================
# Proyecto:  EcoClasifica
# Archivo:   calibrar_servo.py
# Objetivo:  Calibración del servo continuo (W-03/B-02): tiempos de ida/regreso y lectura del sensor desde el REPL.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

# Uso: i 1170 (ida 1170 ms) · r 1100 (regreso) · s (paro) · l (leer sensor) · q (salir)
import time
from hal.servo_continuo import ServoContinuo
from hal.linea import SeguidorLinea

servo = ServoContinuo()
linea = SeguidorLinea()
print("i <ms> | r <ms> | s | l | q")
try:
    while True:
        partes = input("> ").split()
        if not partes:
            continue
        c = partes[0]
        if c == "q":
            break
        elif c == "s":
            servo.detener()
        elif c == "l":
            for _ in range(10):
                print("crudo =", linea.crudo())
                time.sleep_ms(200)
        elif c in ("i", "r") and len(partes) == 2:
            (servo.ida if c == "i" else servo.regreso)()
            time.sleep_ms(int(partes[1]))
            servo.detener()
        else:
            print("Comando no válido")
finally:
    servo.detener()
