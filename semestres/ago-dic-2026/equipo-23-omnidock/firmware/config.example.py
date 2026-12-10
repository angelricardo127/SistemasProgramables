# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  config.example.py
# Objetivo: Plantilla de credenciales. Cópiala como config.py (ignorado por Git).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
# Copia este archivo como config.py, pon tus redes y súbelo a las DOS placas
# (ESP32 principal y ESP32-S3 CAM). config.py nunca se sube a Git.

# Redes en orden de prioridad. La ESP32 prueba una por una hasta conectar.
REDES = [
    {
        # 1) Zona móvil de la laptop (Windows, banda 2.4 GHz). La laptop
        #    siempre tiene 192.168.137.1 ahí: funciona igual en casa y en la escuela.
        "ssid": "NOMBRE_ZONA_MOVIL",
        "pass": "CONTRASENA_ZONA_MOVIL",
        "broker": "192.168.137.1",
    },
    {
        # 2) Red de la escuela (respaldo). El broker es la IP de la laptop en esa red.
        "ssid": "NOMBRE_RED_ESCUELA",
        "pass": "CONTRASENA_RED_ESCUELA",
        "broker": "192.168.200.X",
    },
    {
        # 3) Red de casa (respaldo).
        "ssid": "NOMBRE_RED_CASA",
        "pass": "CONTRASENA_RED_CASA",
        "broker": "192.168.1.X",
    },
]

WIFI_SSID = REDES[0]["ssid"]
WIFI_PASS = REDES[0]["pass"]
MQTT_BROKER = REDES[0]["broker"]

# Usuario y contraseña del broker Mosquitto (ver servidor/mosquitto/LEEME.md).
# Déjalos en None mientras el broker no pida contraseña.
MQTT_USER = None
MQTT_PASS = None

# Los LED blancos (GPIO 23) de esta alcancía prenden con el pin en 0 (sus patas negativas van
# al GPIO). Si los conectas con un transistor NPN, cambia a False.
LUZ_ENCENDIDA_EN_BAJO = True

# Ranura de billetes (receptor con 10 kohm): reposo ~1.4 V, con billete ~2.4 V.
# Al arrancar mide el reposo y pone el umbral este margen arriba (~1.9 V).
MARGEN_IR_BILLETE_V = 0.50

# Monedas: cuanto espera (ms) sin que la moneda cruce otra barrera antes de
# decidir que ya cayo en su ventana. Mas bajo = detecta mas rapido $1, $2 y $5;
# muy bajo puede contar una moneda lenta antes de que llegue a la siguiente barrera.
ESPERA_MONEDA_MS = 500
