# ============================================
# Proyecto: SafeDrop IA
# Archivo: hx711_mqtt_prueba.py
# Objetivo: Probar el sensor HX711 mediante MQTT.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# Proyecto: SafeDrop | Equipo 09
# Objetivo: Prueba unitaria de peso HX711 por MQTT.
# Integrantes: Alan Medina Rivas - 23240426; Victor Hugo Ojeda Cabrera - 23240390
# Sistemas Programables - ISC TecNM Leon | ago-dic-2026
"""SafeDrop - prueba individual HX711 por MQTT (ESP32 MicroPython).

Archivos que deben estar en la ESP32: hx711.py nuevo y config.py privado.
No ejecutar al mismo tiempo que safedrop_integrado.py.
La plataforma debe estar vacia durante la tara al comienzo.
"""
import time
import network
from machine import Pin
from umqtt.simple import MQTTClient
from hx711 import HX711
from config import WIFI_SSID, WIFI_PASSWORD, BROKER_IP

TOPICO_RAW = b"safedrop/sensores/peso_raw"
TOPICO_G = b"safedrop/sensores/peso_g"
FACTOR = 385.56  # Provisional: calibrado por equipo usando 597 g.
MUESTRAS_TARA = 10
MUESTRAS_PESO = 3

sensor = HX711(dout=32, pd_sck=33, gain=128)

def lectura():
    n = sensor.read(timeout_ms=1200)
    if n is None or n in (-8388608, 8388607):
        return None
    return n

def promedio(cantidad):
    valores = []
    for _ in range(cantidad):
        v = lectura()
        if v is None:
            return None
        valores.append(v)
        time.sleep_ms(100)
    return sum(valores) / len(valores)

def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        for _ in range(20):
            if wlan.isconnected():
                break
            time.sleep(1)
    if not wlan.isconnected():
        raise RuntimeError("No se pudo conectar a WiFi")
    print("WiFi:", wlan.ifconfig()[0])

print("=== PRUEBA UNITARIA HX711 POR MQTT ===")
print("Deja la plataforma VACIA durante la tara")
time.sleep(3)
cero = promedio(MUESTRAS_TARA)
if cero is None:
    raise RuntimeError("HX711 no da lecturas validas: revisar GND/VCC/DT/SCK y sensor")
print("Tara RAW:", round(cero, 1))
conectar_wifi()
cliente = MQTTClient(b"safedrop_hx711_prueba", BROKER_IP, port=1883, keepalive=60)
cliente.connect()
print("MQTT conectado; colocando y retirando peso")
try:
    while True:
        raw = promedio(MUESTRAS_PESO)
        if raw is None:
            print("HX711: sin lectura valida")
        else:
            g = round((raw - cero) / FACTOR, 1)
            cliente.publish(TOPICO_RAW, str(int(round(raw))).encode())
            cliente.publish(TOPICO_G, str(g).encode())
            print("RAW:", round(raw), "peso:", g, "g")
        time.sleep(1)
finally:
    cliente.disconnect()
