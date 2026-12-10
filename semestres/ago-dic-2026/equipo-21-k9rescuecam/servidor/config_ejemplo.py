# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: config_ejemplo.py
# Objetivo: Plantilla de configuración local para el servidor MQTT e IPs
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León (ago-dic-2026)
# ============================================

MQTT_BROKER = "127.0.0.1"          # IP local de la PC con Mosquitto (en las ESP32 usar IP LAN, ej. 192.168.1.50)
MQTT_PORT = 1883
MQTT_USER = "TU_USUARIO_MQTT"
MQTT_PASSWORD = "TU_PASSWORD_MQTT"

IP_CAMARA = "192.168.137.218"
IP_PRINCIPAL = "192.168.137.219"