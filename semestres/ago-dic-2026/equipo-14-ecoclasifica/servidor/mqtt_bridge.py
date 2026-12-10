# ============================================
# Proyecto:  EcoClasifica
# Archivo:   mqtt_bridge.py
# Objetivo:  Puente MQTT -> Firebase: guarda las últimas 10 decisiones (con hora), la última y los contadores por clase.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
# Variables de entorno (nunca en el repo):
#   MQTT_BROKER, MQTT_USER, MQTT_PASS
#   FIREBASE_KEY  = ruta al JSON de la cuenta de servicio (fuera del repo)
#   FIREBASE_URL  = https://TU-PROYECTO-default-rtdb.firebaseio.com

import json
import os
import sys
from datetime import datetime

import firebase_admin
import paho.mqtt.client as mqtt
from firebase_admin import credentials, db

MAX_DECISIONES = 10

BROKER = os.environ.get("MQTT_BROKER", "localhost")
USUARIO = os.environ.get("MQTT_USER", "admin")
CLAVE = os.environ.get("MQTT_PASS", "Ariel2026")
FIREBASE_KEY = os.environ.get("FIREBASE_KEY")
FIREBASE_URL = os.environ.get("FIREBASE_URL")

T_DECISION = "ecoclasifica/ia/decision"
NOMBRES = {"otros": "Otros", "papel": "Papel", "plastico": "Plástico", "metal": "Metal"}

if not FIREBASE_KEY or not FIREBASE_URL:
    sys.exit("Faltan las variables de entorno FIREBASE_KEY y FIREBASE_URL")

firebase_admin.initialize_app(credentials.Certificate(FIREBASE_KEY), {"databaseURL": FIREBASE_URL})
raiz = db.reference("ecoclasifica")


def clave(n):
    return "{:06d}".format(n)


def iniciar_contador():
    """Lee lo que ya hay en Firebase, deja solo las últimas MAX_DECISIONES y regresa el último número."""
    existentes = raiz.child("decisiones").get() or {}
    claves = sorted(existentes.keys())
    for k in claves[:-MAX_DECISIONES]:
        raiz.child("decisiones").child(k).delete()
    return int(claves[-1]) if claves else 0


contador = iniciar_contador()


def guardar(clase, confianza, origen):
    global contador
    contador += 1
    ahora = datetime.now().astimezone()
    registro = {
        "n": contador,
        "clase": clase,
        "nombre": NOMBRES[clase],
        "confianza": confianza,
        "origen": origen,
        "fecha": ahora.strftime("%Y-%m-%d"),
        "hora": ahora.strftime("%H:%M:%S"),
        "ts": int(ahora.timestamp() * 1000),
    }
    raiz.child("decisiones").child(clave(contador)).set(registro)
    raiz.child("ultima").set(registro)
    raiz.child("contadores").child(clase).transaction(lambda v: (v or 0) + 1)
    viejo = contador - MAX_DECISIONES
    if viejo > 0:
        raiz.child("decisiones").child(clave(viejo)).delete()
    print("{} - {} ({}) {}".format(contador, NOMBRES[clase], confianza, registro["hora"]))


def al_conectar(cliente, userdata, flags, rc, props=None):
    print("MQTT conectado, código:", rc)
    cliente.subscribe(T_DECISION)


def al_mensaje(cliente, userdata, msg):
    try:
        datos = json.loads(msg.payload.decode())
        clase = datos.get("clase", "otros")
        if clase not in NOMBRES:
            clase = "otros"
        confianza = round(float(datos.get("confianza", 0)), 3)
        guardar(clase, confianza, datos.get("origen", "modelo"))
    except Exception as e:
        print("Error guardando en Firebase:", e)


if __name__ == "__main__":
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ecoclasifica_puente")
    cliente.username_pw_set(USUARIO, CLAVE)
    cliente.on_connect = al_conectar
    cliente.on_message = al_mensaje
    cliente.connect(BROKER, 1883, 60)
    cliente.loop_forever()
