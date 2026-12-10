# ============================================
# Proyecto:  EcoClasifica
# Archivo:   clasificador.py
# Objetivo:  Servidor que recibe fotos por MQTT, las clasifica con el modelo y responde el código 0-3 del bote.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

import io
import json
import os
import sys

import numpy as np
import paho.mqtt.client as mqtt
import tensorflow as tf
from PIL import Image

CARPETA = os.path.dirname(os.path.abspath(__file__))
TAMANO = (224, 224)
UMBRAL = 0.60              # por debajo de esto se manda el código 0 ("otros")

BROKER = os.environ.get("MQTT_BROKER", "localhost")
USUARIO = os.environ.get("MQTT_USER", "admin")
CLAVE = os.environ.get("MQTT_PASS", "")

T_FRAME = "ecoclasifica/cam/frame"
T_CLASE = "ecoclasifica/ia/clase"
T_DECISION = "ecoclasifica/ia/decision"

# Código del bote (el que entienden las dos placas). Se obtiene por NOMBRE de clase, no por índice.
CODIGO_POR_CLASE = {"otros": 0, "papel": 1, "plastico": 2, "metal": 3}

print("Cargando modelo...")
modelo = tf.keras.models.load_model(os.path.join(CARPETA, "ecoclasifica.keras"))
with open(os.path.join(CARPETA, "class_names.json"), encoding="utf-8") as f:
    CLASES = json.load(f)
# La primera predicción es lenta; se hace una de relleno para que la real responda rápido.
modelo.predict(np.zeros((1, TAMANO[0], TAMANO[1], 3), dtype=np.float32), verbose=0)
print("Modelo listo. Clases:", CLASES)


def clasificar(jpeg_bytes):
    """Regresa (indice, clase, confianza) para una imagen JPEG."""
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB").resize(TAMANO)
    x = np.array(img, dtype=np.float32)  # el modelo ya trae el preprocesado dentro
    probs = modelo.predict(np.expand_dims(x, 0), verbose=0)[0]
    i = int(np.argmax(probs))
    return i, CLASES[i], float(probs[i])


def a_codigo(clase, conf):
    """Código 0-3 del bote; 0 si la confianza es baja o la clase no se reconoce."""
    if conf < UMBRAL:
        return 0
    return CODIGO_POR_CLASE.get(clase, 0)


def al_conectar(cliente, userdata, flags, rc, props=None):
    if rc.is_failure:
        print("MQTT: no se pudo conectar:", rc)
        return
    print("MQTT conectado")
    cliente.subscribe(T_FRAME)


def al_mensaje(cliente, userdata, msg):
    with open(os.path.join(CARPETA, "ultimo_frame.jpg"), "wb") as f:
        f.write(msg.payload)  # sirve para ver qué está viendo la cámara
    try:
        indice, clase, conf = clasificar(msg.payload)
    except Exception as e:
        print("Error clasificando:", e)
        cliente.publish(T_CLASE, "0")   # error = código 0: no se mueve nada
        return

    codigo = a_codigo(clase, conf)
    print("Detectado: {} ({:.0%}) -> código {}".format(clase, conf, codigo))
    cliente.publish(T_CLASE, str(codigo))
    cliente.publish(T_DECISION, json.dumps(
        {"clase": clase, "confianza": round(conf, 3), "codigo": codigo}))


if __name__ == "__main__":
    # Modo prueba sin MQTT:  python clasificador.py foto.jpg
    if len(sys.argv) > 1:
        with open(sys.argv[1], "rb") as f:
            i, c, p = clasificar(f.read())
            print(c, "{:.0%}".format(p), "-> código", a_codigo(c, p))
        sys.exit()

    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ecoclasifica_servidor")
    cliente.username_pw_set(USUARIO, CLAVE)
    cliente.on_connect = al_conectar
    cliente.on_message = al_mensaje
    cliente.connect(BROKER, 1883, 60)
    cliente.loop_forever()