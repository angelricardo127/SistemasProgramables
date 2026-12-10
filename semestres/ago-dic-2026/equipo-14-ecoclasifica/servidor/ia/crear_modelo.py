# ============================================
# Proyecto:  EcoClasifica
# Archivo:   probar_modelo.py
# Objetivo:  Prueba local del modelo de IA: clasifica una foto y muestra los porcentajes por clase.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

import json
import sys

import numpy as np
import tensorflow as tf
from PIL import Image

# 1. Cargar el modelo y la lista de nombres
modelo = tf.keras.models.load_model("ecoclasifica.keras")
with open("class_names.json", encoding="utf-8") as f:
    clases = json.load(f)

# 2. Preparar la foto: 224x224, valores crudos 0-255 (el modelo ya escala por dentro)
from PIL import ImageOps
img = ImageOps.exif_transpose(Image.open(sys.argv[1])).convert("RGB").resize((224, 224))
x = np.array(img, dtype=np.float32)
x = np.expand_dims(x, 0)

# 3. Preguntarle al modelo y traducir el resultado
probs = modelo.predict(x, verbose=0)[0]
for nombre, p in zip(clases, probs):
    print(nombre, "{:.1%}".format(p))
print("Resultado:", clases[int(np.argmax(probs))])