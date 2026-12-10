# ============================================
# Proyecto:  cineSphere4D
# Archivo:   esp32cam/config.py
# Objetivo:  Pines, red WiFi y parámetros de video de la ESP32-CAM (Freenove ESP32-WROVER-DEV + OV3660)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Esta carpeta es SOLO para la placa de la cámara (no se sube al ESP32 principal).
# Firmware: MicroPython 1.27 de cnadler86/micropython-camera-API, imagen WROVER_KIT.
# Subir (desde firmware/esp32cam):
#     py -3 -m mpremote connect COM8 cp config.py main.py : + reset
#
# La red WiFi NO se escribe aquí: se manda desde la interfaz (ventana Conexión) y
# la cámara la guarda en wifi.json dentro de la placa.
#

# ---------------------------------------------------------------- Enlace con el ESP32 principal (UART)
# OJO: en la WROVER los GPIO16/17 son de la PSRAM y los de la cámara están ocupados.
# Se usan GPIO32/33, que están libres en la Freenove WROVER-DEV.
UART_ID = 1  # UART1 de la ESP32-CAM
UART_TX_PIN = 32          # GPIO32 -> GPIO16 (RX2) del ESP32 principal
UART_RX_PIN = 33          # GPIO33 <- GPIO17 (TX2) del ESP32 principal
UART_BAUDRATE = 115200    # debe coincidir con CAM_BAUDRATE en firmware/config.py
STATUS_PERIOD_S = 5       # cada cuánto avisa su estado al ESP32

# ---------------------------------------------------------------- WiFi (solo 2.4 GHz)
WIFI_FILE = "wifi.json"   # archivo en la placa con la red guardada
WIFI_TIMEOUT_S = 20       # tiempo máximo para conectarse
WIFI_RETRY_S = 15         # espera antes de reintentar si falla
WIFI_ONLY_BG = True       # usa solo 802.11b/g: con la cámara encendida el modo "n" se caía (video congelado)

# ---------------------------------------------------------------- Video
HTTP_PORT = 80            # http://IP/  (página), /stream (video MJPEG), /foto (una foto)
WIDTH, HEIGHT = 240, 176  # HQVGA. Con esta placa 160x120 no fue más rápido (el límite es el WiFi)
JPEG_QUALITY = 35         # 60 = mejor imagen pero ~25 % más lento por USB (cada foto pesa más)
CPU_FREQ = 240000000      # CPU al máximo: comprime más rápido
APAGAR_CAMARA_WIFI = True # para el WiFi la cámara se enciende solo al tomar cada foto (encendida tumba el WiFi)
RAFAGA_FOTOS = 10         # fotos por cada vez que se enciende la cámara para el WiFi
RAFAGA_PAUSA_MS = 80      # separación entre esas fotos (para que no salgan casi iguales)
XCLK_FREQ = 20000000      # reloj de la cámara (20 MHz de fábrica; 10 MHz también funciona)

# ---------------------------------------------------------------- Video por el cable USB
# El WiFi de esta placa se cae con la cámara encendida, así que el video también sale por USB:
# la CAM manda fotos JPEG seguidas por su puerto serie y la PC las lee (servidor/ia/deteccion_efectos.py COM8).
VIDEO_USB = True  # True = también manda video por el USB cuando la PC lo pide
USB_BAUDRATE = 115200     # fija: este firmware no deja cambiar la velocidad del USB (se probó 460800/921600)

# ---------------------------------------------------------------- Varios
LED_PIN = 2               # LED de la placa: parpadea conectando, fijo con WiFi; None para desactivarlo
BOOT_DELAY_S = 3          # pausa al arrancar para poder detenerlo desde Thonny
