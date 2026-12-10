# ============================================
# Proyecto:  Mano Robotica LSM
# Archivo:   config_ejemplo.py
# Equipo:    Mayra Nayelli González Hernández 23240399
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# Instrucciones: Copia este archivo como 'config.py' y coloca tus claves reales.
# =============================================================================

# Punto de Acceso propio de la ESP32 (usa una contraseña segura de 8+ caracteres)
AP_SSID = "Mano_Robotica_AP"
AP_PASS = "ManoRobotica_2026!"

# Red Wi-Fi externa por defecto (2.4 GHz)
DEFAULT_WIFI_SSID = "TU_RED_WIFI_2.4G"
DEFAULT_WIFI_PASS = "TU_CONTRASENA_WIFI"

# URL unificada de IP Webcam (debe coincidir con camara_mano.py)
IP_CAMARA_DEFAULT = "http://192.168.1.100:8080/video"

# Configuración MQTT
MQTT_BROKER = "broker.emqx.io"
MQTT_PORT = 1883
TOPICO_ESTADO_ACT = b"mano_itl/s3"
TOPICO_IP_LOCAL   = b"mano_itl/ip"
TOPICO_CMD_MANO_1 = b"mano_itl/a1/cmd"
TOPICO_CMD_MANO_2 = b"mano_itl/a2/cmd"
