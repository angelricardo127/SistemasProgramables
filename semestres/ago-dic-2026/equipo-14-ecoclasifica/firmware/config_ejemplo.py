# ============================================
# Proyecto:  EcoClasifica
# Archivo:   config_ejemplo.py
# Objetivo:  Plantilla de configuración
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

# ---- Red y MQTT (NO subir credenciales reales) ----
WIFI_SSID = ""
WIFI_PASS = ""
MQTT_BROKER = "X.X.X.X"   # IPv4 de la laptop (ipconfig)
MQTT_PUERTO = 1883
MQTT_USER = ""
MQTT_PASS = ""

KEEPALIVE_S = 60
TIMEOUT_WIFI_MS = 15000
INTERVALO_REINTENTO_RED_MS = 5000
INTERVALO_PING_MS = 20000

ID_CLIENTE_MECANISMO = "ecoclasifica_mecanismo"
ID_CLIENTE_CAM = "ecoclasifica_cam"

# =====================================================
# DEVKIT (mecanismo)  — pines propuestos (D-02 / 2.1)
# =====================================================
PIN_SERVO = 18          # tu prueba anterior usaba GPIO13: ajusta si así lo cableaste
PIN_LINEA = 35          # solo entrada, sin pull-up interno
PIN_BUZZER = 26
BUZZER_ACTIVO_BAJO = False

LINEA_VALOR_TAPA = 0    # valor que lee sobre la tapa blanca (verificar polaridad, B-01)
LINEA_MUESTRAS = 4      # lecturas iguales seguidas para aceptar un cambio (antirrebote)

# Servo MG995 continuo (valores de auxiliar1.py; recalibrar en B-02)
SERVO_DUTY_NEUTRO = 77
SERVO_DUTY_IDA = 50         # sentido horario visto desde arriba (si va al revés, intercambia IDA/REGRESO)
SERVO_DUTY_REGRESO = 102
T_SECTOR_MS = {1: 1170, 2: 2340, 3: 3510}   # giro desde 0 hasta cada sector (medir en W-03)

VENTANA_TIRAR_MS = 5000
REGRESO_TIMEOUT_MS = 9000
AJUSTE_REGRESO_MS = 0       # giro extra tras detectar el borde (si frena corto/largo)
BUZZER_OFF_AL_INICIAR_REGRESO = False   # Q-01: False = apaga al terminar de volver

# =====================================================
# WROVER (cámara) — pines PROPUESTOS, verificar en W-01
# Libres tras la cámara: 13, 14, 32, 33 (+15 con pull-up de I2C)
# =====================================================
PIN_TRIG = 14
PIN_ECHO = 33           # con divisor de voltaje 5 V -> 3.3 V
PIN_RELE = 32
PIN_SDA = 13
PIN_SCL = 15            # pin de arranque: el pull-up del I2C lo deja en alto, es válido
RELE_ACTIVO_BAJO = False

DISTANCIA_MIN_CM = 2
DISTANCIA_MAX_CM = 400
INTERVALO_DIST_MS = 100
UMBRAL_MOV_CM = 3       # cambio que cuenta como movimiento (ajustar en B-05)


QUIETO_MS = 2000
FLASH_MS = 3000
CAM_RESOLUCION = "UXGA"
CAM_CALIDAD_JPEG = 10
CAM_XCLK_MHZ = 10
FRAMES_CALENTAMIENTO = 3
MSG_RESULTADO_MS = 5000
CLASE_TIMEOUT_MS = 20000    # propuesto
LISTO_TIMEOUT_MS = 30000    # propuesto
