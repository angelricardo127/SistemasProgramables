# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo:   mqtt_bridge.py
# Objetivo: Servidor Flask, visión artificial (YuNet + SFace) y cliente MQTT autenticado
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León
# Semestre: ago-dic-2026
# ============================================

import json
import os
import socket
import sys
import threading
import time
import cv2
import numpy as np
import requests
import paho.mqtt.client as mqtt
from requests.adapters import HTTPAdapter
from flask import Flask, Response, jsonify, send_from_directory
from flask_cors import CORS

CARPETA_SERVIDOR = os.path.dirname(os.path.abspath(__file__))
CARPETA_INTERFAZ = os.path.join(os.path.dirname(CARPETA_SERVIDOR), "interfaz")
if CARPETA_SERVIDOR not in sys.path:
    sys.path.insert(0, CARPETA_SERVIDOR)

from IA.analizador_ia import AnalizadorIA
from IA.controlador_arnes import ControladorArnes

# ================= CONFIGURACIÓN LOCAL (config.py) =================
try:
    from config import (
        MQTT_BROKER,
        MQTT_PORT,
        MQTT_USER,
        MQTT_PASSWORD,
        IP_CAMARA,
        IP_PRINCIPAL,
    )
except ImportError:
    raise SystemExit(
        "Falta servidor/config.py. Copia servidor/config_ejemplo.py como "
        "servidor/config.py y coloca tus credenciales de Mosquitto."
    )

IP_HOTSPOT_PC = "192.168.137.1"
UMBRAL_ENTRADA = 0.42
UMBRAL_ACTIVO = 0.37
TIEMPO_CONFIRMACION_DESCONOCIDO = 10.0

TOPIC_TELEMETRIA = "k9locate_cookie/telemetria"
TOPIC_COMANDOS = "k9locate_cookie/comandos"


class AdaptadorInterfazLocal(HTTPAdapter):
    def __init__(self, ip_origen, **kwargs):
        self.source_address = (ip_origen, 0)
        super().__init__(**kwargs)

    def init_poolmanager(self, *args, **kwargs):
        kwargs["source_address"] = self.source_address
        return super().init_poolmanager(*args, **kwargs)


def _crear_sesion_local():
    sesion = requests.Session()
    sesion.trust_env = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((IP_HOTSPOT_PC, 0))
        s.close()
        sesion.mount("http://192.168.137.", AdaptadorInterfazLocal(IP_HOTSPOT_PC))
    except Exception:
        pass
    return sesion


app = Flask(__name__)
CORS(app)

ia = AnalizadorIA(
    umbral_confianza=UMBRAL_ENTRADA,
    umbral_mantener=UMBRAL_ACTIVO,
    ventana_votos=5,
)
arnes = ControladorArnes(IP_PRINCIPAL)

frame_actual = None
lock_frame = threading.Lock()

inicio_desconocido = None
ultimo_visto_desconocido = 0.0
cooldown_alerta = 0
alerta_id_actual = 0

estado_ia = {
    "detectado": False,
    "es_familiar": False,
    "nombre": None,
    "buzzer_alerta": False,
    "alerta_id": 0,
    "mensaje": "IA: Buscando rostros...",
}

estado_mqtt = {
    "conectado": False,
    "broker": MQTT_BROKER,
    "topic_telemetria": TOPIC_TELEMETRIA,
    "topic_comandos": TOPIC_COMANDOS,
    "ultima_telemetria": {},
    "ultimo_comando": None,
}


def _on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        estado_mqtt["conectado"] = True
        client.subscribe(TOPIC_TELEMETRIA)
        print(f"[✓ MQTT] Conectado a {MQTT_BROKER} | Suscrito a '{TOPIC_TELEMETRIA}'")
    else:
        estado_mqtt["conectado"] = False
        print(f"[X MQTT] Error de conexión/autenticación (código: {reason_code})")


def _on_disconnect(client, userdata, flags, reason_code, properties=None):
    estado_mqtt["conectado"] = False
    print("[!] Desconectado del broker MQTT, reintentando...")


def _on_message(client, userdata, msg):
    try:
        texto = msg.payload.decode("utf-8", "ignore")
        estado_mqtt["ultima_telemetria"] = json.loads(texto)
    except Exception:
        pass


try:
    cliente_mqtt = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="k9locate_servidor_ia"
    )
except AttributeError:
    cliente_mqtt = mqtt.Client(client_id="k9locate_servidor_ia")

cliente_mqtt.on_connect = _on_connect
cliente_mqtt.on_disconnect = _on_disconnect
cliente_mqtt.on_message = _on_message
cliente_mqtt.username_pw_set(MQTT_USER, MQTT_PASSWORD)


def iniciar_mqtt():
    try:
        cliente_mqtt.connect_async(MQTT_BROKER, MQTT_PORT, keepalive=30)
        cliente_mqtt.loop_start()
    except Exception as e:
        print(f"[X MQTT] Error iniciando cliente MQTT: {e}")


def publicar_comando_mqtt(comando):
    estado_mqtt["ultimo_comando"] = comando
    if estado_mqtt["conectado"]:
        try:
            cliente_mqtt.publish(TOPIC_COMANDOS, comando)
            print(f"[MQTT TX] Publicado en '{TOPIC_COMANDOS}': {comando}")
        except Exception as e:
            print(f"[X MQTT] Error publicando comando: {e}")


def hilo_captura_fotos():
    global frame_actual, estado_ia, inicio_desconocido, ultimo_visto_desconocido, cooldown_alerta, alerta_id_actual
    url_foto = f"http://{IP_CAMARA}:8080/foto"
    sesion = _crear_sesion_local()
    ultimo_log_error = 0

    while True:
        try:
            res = sesion.get(
                url_foto, timeout=(3.0, 4.0), headers={"Connection": "close"}
            )
            if res.status_code == 200:
                img_np = np.frombuffer(res.content, dtype=np.uint8)
                cuadro = cv2.imdecode(img_np, cv2.IMREAD_COLOR)

                if cuadro is not None:
                    hay_persona, conocida, imagen_dibujada = ia.evaluar_rostro(cuadro)
                    tiempo_actual = time.time()

                    if hay_persona:
                        if conocida:
                            nombre_persona = ia.ultimo_nombre or "Familiar"
                            inicio_desconocido = None
                            estado_ia["nombre"] = nombre_persona
                            estado_ia["mensaje"] = f"IA: Familiar detectado ({nombre_persona})"
                            estado_ia["detectado"] = True
                            estado_ia["es_familiar"] = True
                        else:
                            if inicio_desconocido is None:
                                inicio_desconocido = tiempo_actual
                            ultimo_visto_desconocido = tiempo_actual

                            segundos_analizando = tiempo_actual - inicio_desconocido
                            estado_ia["nombre"] = None
                            estado_ia["detectado"] = True
                            estado_ia["es_familiar"] = False

                            if segundos_analizando < TIEMPO_CONFIRMACION_DESCONOCIDO:
                                estado_ia["mensaje"] = (
                                    f"IA: Analizando sujeto... ({int(segundos_analizando)}s / {int(TIEMPO_CONFIRMACION_DESCONOCIDO)}s)"
                                )
                            else:
                                estado_ia["mensaje"] = "¡ALERTA: Persona Desconocida!"
                                if tiempo_actual - cooldown_alerta > TIEMPO_CONFIRMACION_DESCONOCIDO:
                                    alerta_id_actual += 1
                                    estado_ia["buzzer_alerta"] = True
                                    estado_ia["alerta_id"] = alerta_id_actual
                                    publicar_comando_mqtt("buzzer_on")
                                    threading.Thread(
                                        target=lambda: arnes.enviar_comando("buzzer_on"),
                                        daemon=True,
                                    ).start()
                                    cooldown_alerta = tiempo_actual
                    else:
                        if (
                            inicio_desconocido is not None
                            and (tiempo_actual - ultimo_visto_desconocido) > 1.5
                        ):
                            inicio_desconocido = None

                        estado_ia["nombre"] = None
                        if inicio_desconocido is None:
                            estado_ia["mensaje"] = "IA: Buscando rostros..."
                        estado_ia["detectado"] = False
                        estado_ia["es_familiar"] = False

                    with lock_frame:
                        frame_actual = imagen_dibujada.copy()
            else:
                time.sleep(0.1)
        except Exception as e:
            if time.time() - ultimo_log_error > 4:
                print(f"[WARN CAM] Reintentando conexión con {IP_CAMARA}: {e}")
                ultimo_log_error = time.time()
            time.sleep(0.15)

        time.sleep(0.15)


def generar_frames():
    global frame_actual
    while True:
        with lock_frame:
            if frame_actual is None:
                img_vacia = np.zeros((240, 320, 3), dtype=np.uint8)
                cv2.putText(
                    img_vacia,
                    "Conectando...",
                    (80, 120),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 255),
                    1,
                )
                ret, buffer = cv2.imencode(".jpg", img_vacia)
            else:
                ret, buffer = cv2.imencode(
                    ".jpg", frame_actual, [cv2.IMWRITE_JPEG_QUALITY, 80]
                )
            frame_bytes = buffer.tobytes()

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )
        time.sleep(0.04)


@app.route("/")
def inicio():
    return send_from_directory(CARPETA_INTERFAZ, "index.html")


@app.route("/video_ia")
def video_ia():
    return Response(
        generar_frames(), mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/estado_ia")
def get_estado_ia():
    return jsonify(estado_ia)


@app.route("/estado_mqtt")
def get_estado_mqtt():
    return jsonify(estado_mqtt)


@app.route("/mqtt_comando/<accion>", methods=["GET", "POST"])
def enviar_mqtt_web(accion):
    publicar_comando_mqtt(accion)
    return jsonify({"ok": True, "comando": accion})


@app.route("/apagar_alerta_ia", methods=["GET", "POST"])
def apagar_alerta_ia():
    global inicio_desconocido, cooldown_alerta
    estado_ia["buzzer_alerta"] = False
    inicio_desconocido = None
    cooldown_alerta = time.time()
    publicar_comando_mqtt("buzzer_off")
    threading.Thread(
        target=lambda: arnes.enviar_comando("buzzer_off"),
        daemon=True,
    ).start()
    return jsonify({"ok": True})


if __name__ == "__main__":
    iniciar_mqtt()
    t = threading.Thread(target=hilo_captura_fotos, daemon=True)
    t.start()
    app.run(host="0.0.0.0", port=5000, threaded=True)