# ============================================
# Proyecto:  Mano Robotica LSM
# Archivo:   camara_mano.py
# Objetivo:  conecta con la camara del telefono
# Equipo:    Mayra NAyelli González Hernández 23240399
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import paho.mqtt.client as mqtt
import urllib.request
import os
import sys
import time
import math

# =============================================================================
# 1. CONFIGURACIÓN DE CÁMARA Y MQTT (IP UNIFICADA CON firmware/config_ejemplo.py)
# =============================================================================
IP_CAMARA_DEFAULT = "http://192.168.1.100:8080/video"
URL_CAMARA = sys.argv[1] if len(sys.argv) > 1 else os.getenv("IP_CAMARA", IP_CAMARA_DEFAULT)

MQTT_BROKER = "broker.emqx.io"
MQTT_PORT = 1883
TOPICO_COMANDO = "mano_itl/a1/cmd"
TOPICO_FRAME = "mano_itl/cam/frame"

MODELO_PATH = "hand_landmarker.task"
if not os.path.exists(MODELO_PATH):
    print("Descargando modelo de detección de mano (hand_landmarker.task)...")
    url_modelo = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
    urllib.request.urlretrieve(url_modelo, MODELO_PATH)
    print("Modelo descargado correctamente.")

try:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
except AttributeError:
    client = mqtt.Client()

client.connect(MQTT_BROKER, MQTT_PORT, 60)
client.loop_start()
print(f"Conectado a MQTT ({MQTT_BROKER}) -> Publicando en {TOPICO_COMANDO}")

# =============================================================================
# 2. INICIALIZAR MEDIAPIPE HAND LANDMARKER Y CÁMARA
# =============================================================================
base_options = python.BaseOptions(model_asset_path=MODELO_PATH)
options = vision.HandLandmarkerOptions(
    base_options=base_options,
    num_hands=1,
    min_hand_detection_confidence=0.6,
    min_hand_presence_confidence=0.6,
    min_tracking_confidence=0.6
)
detector = vision.HandLandmarker.create_from_options(options)

CONEXIONES_MANO = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)
]

print(f"Conectando a cámara en: {URL_CAMARA}")
cap = cv2.VideoCapture(URL_CAMARA)
if not cap.isOpened():
    print("ERROR: No se pudo abrir la cámara. Verifica la IP y que ambos estén en el mismo Wi-Fi.")
    print("Tip: Puedes pasar la IP al ejecutar -> python camara_mano.py http://TU_IP:8080/video")
    client.loop_stop()
    client.disconnect()
    sys.exit(1)

ultimo_envio = 0
ultimo_comando = ""

def distancia(p1, p2):
    return math.hypot(p1.x - p2.x, p1.y - p2.y)

def clasificar_letra(estados, lm):
    # estados = [Pulgar, Índice, Medio, Anular, Meñique] (True = abierto, False = cerrado)
    # Detectar seña 'F' (pulgar e índice tocándose con los otros 3 dedos abiertos)
    if estados[2] and estados[3] and estados[4] and distancia(lm[4], lm[8]) < 0.06:
        return "F"

    mapa_senas = {
        (True,  True,  True,  True,  True):  "ABIERTA",
        (False, False, False, False, False): "PUNO / S",
        (True,  False, False, False, False): "A",
        (False, True,  True,  True,  True):  "B",
        (False, True,  False, False, False): "D",
        (False, False, False, False, True):  "I",
        (True,  True,  False, False, False): "L",
        (False, True,  True,  False, False): "V",
        (False, True,  True,  True,  False): "W",
        (True,  False, False, False, True):  "Y",
    }
    return mapa_senas.get(tuple(estados), "GESTO")

print("Cámara conectada. Muestra tu mano frente al teléfono (Presiona 'q' para salir).")

# =============================================================================
# 3. BUCLE DE DETECCIÓN Y ENVÍO EN TIEMPO REAL
# =============================================================================
try:
    while True:
        ret, frame = cap.read()
        if not ret:
            print("Esperando señal de video del teléfono...")
            time.sleep(0.5)
            continue

        frame = cv2.resize(frame, (640, 480))
        alto, ancho, _ = frame.shape
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        resultados = detector.detect(mp_image)

        estado_texto = "Sin mano detectada"

        if resultados.hand_landmarks:
            for lm in resultados.hand_landmarks:
                puntos = [(int(p.x * ancho), int(p.y * alto)) for p in lm]
                for ini, fin in CONEXIONES_MANO:
                    cv2.line(frame, puntos[ini], puntos[fin], (0, 255, 0), 2)
                for cx, cy in puntos:
                    cv2.circle(frame, (cx, cy), 4, (0, 0, 255), -1)

                # 1. Pulgar (tope seguro: 10° abierto, 55° cerrado — límite físico 60°)
                pulgar_abierto = distancia(lm[4], lm[17]) > distancia(lm[3], lm[17])
                ang_pulgar = 10 if pulgar_abierto else 55

                # 2. Índice, Medio, Anular y Meñique (10° abierto, 165° cerrado)
                tips = [8, 12, 16, 20]
                pips = [6, 10, 14, 18]
                estados_dedos = [pulgar_abierto]
                angulos_dedos = []
                for tip, pip in zip(tips, pips):
                    abierto = lm[tip].y < lm[pip].y
                    estados_dedos.append(abierto)
                    angulos_dedos.append(10 if abierto else 165)

                etiqueta = clasificar_letra(estados_dedos, lm)
                comando = f"{ang_pulgar},{angulos_dedos[0]},{angulos_dedos[1]},{angulos_dedos[2]},{angulos_dedos[3]}|{etiqueta}"
                estado_texto = f"Letra: {etiqueta} | Ang: {ang_pulgar},{angulos_dedos[0]},{angulos_dedos[1]},{angulos_dedos[2]},{angulos_dedos[3]}"

                ahora = time.time()
                if (ahora - ultimo_envio) > 0.25 and comando != ultimo_comando:
                    client.publish(TOPICO_COMANDO, comando)

                    _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 40])
                    client.publish(TOPICO_FRAME, buffer.tobytes())

                    print(f"frame recibido -> IA detecta [{etiqueta}] -> actuador activado")
                    ultimo_comando = comando
                    ultimo_envio = ahora

        cv2.putText(frame, estado_texto, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 255, 0), 2)
        cv2.imshow("Control de Mano Robotica - Camara Telefono", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
finally:
    cap.release()
    cv2.destroyAllWindows()
    client.loop_stop()
    client.disconnect()
