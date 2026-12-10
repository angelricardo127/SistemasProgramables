# ============================================
# Proyecto:  EcoClasifica
# Archivo:   cam/prueba_cam.py
# Objetivo:  Prueba de banco de la cámara sin WiFi: LCD (B-04), HC-SR04 (B-05) y relé (B-06).
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

import time
from hc_sr04 import HCSR04
from rele import Rele
from pantalla import Pantalla

pantalla = Pantalla()
sensor = HCSR04()
rele = Rele()

print("--- 1/3 LCD: 5 mensajes ---")
for m in ("Pon tu basura sobre la tapa de abajo", "Foto tomada, retira tu basura",
          "Tu basura es papel", "Tu basura es plástico", "Tu basura es metal"):
    pantalla.mostrar(m)
    time.sleep(1.5)

print("--- 2/3 HC-SR04: acerca y aleja la mano (30 lecturas) ---")
for _ in range(30):
    d = sensor.leer_cm()
    print("Distancia =", "sin lectura" if d is None else "{:.1f} cm".format(d))
    time.sleep_ms(300)

print("--- 3/3 Relé: 5 clics (sin foco conectado la primera vez) ---")
for _ in range(5):
    rele.encender()
    time.sleep(1)
    rele.apagar()
    time.sleep(1)
print("Si hace clic al revés, cambia RELE_ACTIVO_BAJO en config.py")
print("--- Prueba completa ---")
