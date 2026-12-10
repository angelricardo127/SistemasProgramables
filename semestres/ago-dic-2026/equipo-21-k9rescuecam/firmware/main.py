# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: main.py
# Objetivo: Leer sensores, controlar actuadores y gestionar comunicación MQTT y HTTP en la ESP32 principal
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León
# Semestre: ago-dic-2026
# ============================================

import network
import socket
import time
from umqtt.simple import MQTTClient
from hal.sensores import GestorSensores
from hal.actuadores import GestorActuadores

try:
    from config import (
        SSID,
        PASSWORD,
        MQTT_BROKER,
        MQTT_PORT,
        MQTT_USER,
        MQTT_PASSWORD,
    )
except ImportError:
    SSID = "TU_RED"
    PASSWORD = "TU_CONTRASEÑA"
    MQTT_BROKER = "TU_BROKER_MQTT"
    MQTT_PORT = 1883
    MQTT_USER = "TU_USUARIO"
    MQTT_PASSWORD = "TU_CONTRASEÑA"

MQTT_CLIENT_ID = "k9locate_esp32_cookie_01"
TOPIC_TELEMETRIA = b"k9locate_cookie/telemetria"
TOPIC_COMANDOS = b"k9locate_cookie/comandos"

wlan = network.WLAN(network.STA_IF)
mqtt_client = None
mqtt_conectado = False
ultimo_intento_mqtt_ms = 0
ultimo_envio_mqtt_ms = 0

sensores = None
actuadores = None


def conectar_wifi(timeout_s=20):
    wlan.active(False)
    time.sleep(0.5)
    wlan.active(True)
    try:
        if hasattr(wlan, "PM_NONE"):
            wlan.config(pm=wlan.PM_NONE)
    except Exception:
        pass
    wlan.connect(SSID, PASSWORD)
    print("Conectando ESP32 Principal a Wi-Fi...")
    inicio = time.time()
    while not wlan.isconnected():
        if time.time() - inicio > timeout_s:
            wlan.disconnect()
            time.sleep(0.5)
            wlan.connect(SSID, PASSWORD)
            inicio = time.time()
        time.sleep(0.5)


def on_mqtt_mensaje(topic, msg):
    comando = msg.decode("utf-8", "ignore").strip()
    print(f"[MQTT RX] {topic.decode()}: {comando}")
    if "soltar_premio" in comando:
        actuadores.soltar_premio()
    elif "buzzer_on" in comando:
        actuadores.encender_alerta()
    elif "buzzer_off" in comando:
        actuadores.apagar_alerta()


def conectar_mqtt():
    global mqtt_client, mqtt_conectado, ultimo_intento_mqtt_ms
    ultimo_intento_mqtt_ms = time.ticks_ms()
    try:
        client = MQTTClient(
            MQTT_CLIENT_ID,
            MQTT_BROKER,
            port=MQTT_PORT,
            user=MQTT_USER or None,
            password=MQTT_PASSWORD or None,
            keepalive=30,
        )
        client.set_callback(on_mqtt_mensaje)
        client.connect()
        client.subscribe(TOPIC_COMANDOS)
        mqtt_client = client
        mqtt_conectado = True
        print(f"[✓ MQTT] Conectado a {MQTT_BROKER}")
    except Exception as e:
        mqtt_conectado = False
        print("[X MQTT] Error de conexión:", e)


def iniciar():
    global sensores, actuadores, mqtt_conectado, ultimo_envio_mqtt_ms

    conectar_wifi()
    print(f"ESP32 Principal Lista -> http://{wlan.ifconfig()[0]}")

    actuadores = GestorActuadores(pin_servo=4, pin_buzzer=25)
    sensores = GestorSensores()
    conectar_mqtt()

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("", 80))
    server.listen(5)
    server.settimeout(0.02)

    while True:
        try:
            if not wlan.isconnected():
                conectar_wifi(timeout_s=10)

            sensores.actualizar_pulso()
            sensores.leer_gps()
            ahora_ms = time.ticks_ms()

            if mqtt_conectado and mqtt_client is not None:
                try:
                    mqtt_client.check_msg()
                    if time.ticks_diff(ahora_ms, ultimo_envio_mqtt_ms) >= 2000:
                        payload = sensores.construir_json(actuadores.estado_buzzer)
                        mqtt_client.publish(TOPIC_TELEMETRIA, payload.encode("utf-8"))
                        ultimo_envio_mqtt_ms = ahora_ms
                except Exception:
                    mqtt_conectado = False
            elif time.ticks_diff(ahora_ms, ultimo_intento_mqtt_ms) >= 10000:
                conectar_mqtt()

            conn, _ = server.accept()
            conn.settimeout(1.0)
            req = conn.recv(1024).decode("utf-8")

            if "/soltar_premio" in req:
                actuadores.soltar_premio()
                conn.send(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK")
            elif "/buzzer_on" in req:
                actuadores.encender_alerta()
                conn.send(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK")
            elif "/buzzer_off" in req:
                actuadores.apagar_alerta()
                conn.send(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK")
            elif "/data" in req:
                sensores.actualizar_pulso()
                sensores.leer_gps()
                json_data = sensores.construir_json(actuadores.estado_buzzer)
                conn.send(
                    b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n"
                    b"Content-Type: application/json\r\n\r\n" + json_data.encode()
                )
            else:
                conn.send(b"HTTP/1.1 404 Not Found\r\n\r\n")

            conn.close()
        except OSError:
            pass
        except Exception:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    iniciar()