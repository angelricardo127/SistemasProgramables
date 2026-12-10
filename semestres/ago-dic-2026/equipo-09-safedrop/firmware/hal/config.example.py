# ============================================
# Proyecto:  SafeDrop
# Archivo:   config.example.py
# Objetivo:  Plantilla de configuracion de red y broker MQTT para ESP32 de control.
# Equipo:    09
# Integrantes:
#   Alan Medina Rivas - 23240426
#   Victor Hugo Ojeda Cabrera - 23240390
# Materia:   Sistemas Programables - ISC TecNM Leon
# Semestre:  ago-dic-2026
# ============================================

# Copiar como config.py en la ESP32; no subir config.py al repositorio.
WIFI_SSID = "NOMBRE_DE_TU_WIFI"
WIFI_PASSWORD = "CONTRASENA_WIFI"
BROKER_IP = "192.168.1.100"  # Reemplazar por la IPv4 de la PC
# Copiar la linea real generada por preparar_clave_v50.py. Nunca publicar la clave.
SERVO_KEY_HEX = ""
