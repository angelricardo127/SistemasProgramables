# ============================================
# Proyecto:  EcoClasifica
# Archivo:   simulador_clase.py
# Objetivo:  Servidor simulado: guarda cada foto de T-01 y responde un código 0-3 en T-02 (sustituye al clasificador en pruebas de escritorio).
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

# Uso:  python simulador_clase.py            (ciclo 1,2,3,0,...)
#       python simulador_clase.py aleatorio
#       python simulador_clase.py 2          (siempre código 2)
# Variables de entorno: MQTT_BROKER (def. localhost), MQTT_USER, MQTT_PASS
import itertools
import json
import os
import random
import sys
import time

import paho.mqtt.client as mqtt

BROKER = os.environ.get("MQTT_BROKER", "localhost")
USER = os.environ.get("MQTT_USER")
PASS = os.environ.get("MQTT_PASS")
MODO = sys.argv[1] if len(sys.argv) > 1 else "ciclo"
RETARDO_S = 1.0

T_FRAME = "ecoclasifica/cam/frame"
T_CLASE = "ecoclasifica/ia/clase"
T_DECISION = "ecoclasifica/ia/decision"
NOMBRES = {0: "otros", 1: "papel", 2: "plastico", 3: "metal"}

ciclo = itertools.cycle([1, 2, 3, 0])
os.makedirs("capturas", exist_ok=True)
n = 0


def siguiente():
    if MODO == "ciclo":
        return next(ciclo)
    if MODO == "aleatorio":
        return random.randint(0, 3)
    return int(MODO)


def on_connect(client, userdata, flags, reason_code, properties):
    print("Conectado al broker:", reason_code)
    client.subscribe(T_FRAME)


def on_message(client, userdata, msg):
    global n
    n += 1
    ruta = os.path.join("capturas", "frame_{:03d}.jpg".format(n))
    with open(ruta, "wb") as f:
        f.write(msg.payload)
    c = siguiente()
    print("Foto {} ({} bytes) -> código {} ({})".format(ruta, len(msg.payload), c, NOMBRES[c]))
    time.sleep(RETARDO_S)
    client.publish(T_CLASE, str(c))
    client.publish(T_DECISION, json.dumps({"clase": NOMBRES[c], "confianza": 1.0}))


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ecoclasifica_servidor")
if USER:
    client.username_pw_set(USER, PASS)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, 1883, 60)
client.loop_forever()
