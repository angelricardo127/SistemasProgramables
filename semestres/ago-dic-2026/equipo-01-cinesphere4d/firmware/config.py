# ============================================
# Proyecto:  cineSphere4D
# Archivo:   config.py
# Objetivo:  Centralizar comunicación (Bluetooth/WiFi), pines y parámetros de los actuadores del ESP32
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# ESTE ES EL ÚNICO ARCHIVO QUE HAY QUE TOCAR para cambiar pines, ángulos,
# velocidades, frecuencias, nombre Bluetooth o PIN. Tras editarlo, súbelo con:
#     mpremote connect COM5 cp config.py :config.py + reset
#
# Placa: ESP32 clásico (ESP32-D0WD-V3, WiFi + Bluetooth) con MicroPython 1.28
#

# ================================================================ COMUNICACIÓN
# "BLE"  -> Bluetooth Low Energy con PIN (la interfaz busca el dispositivo por nombre)
# "WIFI" -> red WiFi propia + servidor HTTP en http://192.168.4.1 (modo anterior)
COMM_MODE = "BLE"  # modo de comunicación con la interfaz: "BLE" o "WIFI"

# ---------------------------------------------------------------- Bluetooth (BLE)
BLE_NAME = "CineSphere"     # nombre que la interfaz busca (máx. ~20 caracteres)
BLE_PIN = "4321"            # la interfaz debe enviar este PIN antes de cualquier orden
BLE_MAX_PIN_TRIES = 3       # intentos fallidos antes de cortar la conexión
BLE_MTU = 247               # tamaño de paquete que se negocia con la PC (23-512)
BLE_RX_BUFFER = 512         # bytes que caben en una escritura de la PC
BLE_STOP_ON_DISCONNECT = True   # al perderse la conexión apaga todo (ventiladores, difusores, motor)
BLE_DEBUG = True            # imprime por USB cada orden recibida y respuesta enviada

# ---------------------------------------------------------------- Red propia (modo punto de acceso)
# Solo se usa con COMM_MODE = "WIFI". La PC se conecta a esta red y la interfaz habla con http://192.168.4.1
AP_SSID = "CineSphere"  # nombre de la red que crea el ESP32
AP_PASSWORD = "cinesphere123"   # mínimo 8 caracteres
AP_CHANNEL = 6  # canal WiFi (1-13) de la red propia
HTTP_PORT = 80  # puerto del servidor HTTP (http://192.168.4.1)

# ---------------------------------------------------------------- Red WiFi existente (modo estación) — PARA DESPUÉS
STA_SSID = "MiRedWiFi"  # nombre de la red WiFi existente
STA_PASSWORD = "MiContrasena"  # contraseña de esa red
STA_TIMEOUT_S = 15  # segundos máximos para conectarse antes de rendirse

# ---------------------------------------------------------------- MQTT — PARA DESPUÉS
MQTT_BROKER = "192.168.1.100"  # IP del servidor MQTT (broker)
MQTT_PORT = 1883  # puerto MQTT estándar sin cifrado
MQTT_CLIENT_ID = "cinesphere-esp32"  # identificador único del ESP32 en el broker
MQTT_USER = None  # usuario del broker (None = sin usuario)
MQTT_PASSWORD = None  # contraseña del broker (None = sin contraseña)
MQTT_KEEPALIVE_S = 60  # segundos entre avisos de "sigo vivo" al broker
MQTT_TOPIC_CMD = b"cinesphere/cmd"        # órdenes que llegan al ESP32
MQTT_TOPIC_STATUS = b"cinesphere/status"  # estado que publica el ESP32

# ================================================================ PINES Y ACTUADORES

# ---------------------------------------------------------------- Ventiladores (2 en paralelo, un MOSFET AOD4184)
FANS_PWM_PIN = 26         # GPIO26 -> PWM+ del AOD4184
FANS_PWM_FREQ = 1000      # Hz (frecuencia del PWM; prueba 25000 si zumban)
FANS_MIN_PERCENT = 0      # súbelo (p. ej. 25) si los ventiladores no arrancan con potencias bajas

# ---------------------------------------------------------------- Motor paso a paso 28BYJ-48 + ULN2003 (mueve los ventiladores)
STEPPER_PINS = [13, 12, 14, 27]   # IN1, IN2, IN3, IN4 del ULN2003
STEPPER_STEP_MS = 0.55            # ms entre pasos A VELOCIDAD MÁXIMA: menor = más rápido (2048 pasos = 1 vuelta)
#   0.55 ≈ 210°/s reales (600° en ~3 s, 1200° en ~6 s). Si vibra, zumba o se salta pasos, súbelo a 0.75 o 1.
STEPPER_START_MS = 3              # arranque suave: primer paso a esta separación y acelera hasta STEPPER_STEP_MS
STEPPER_RAMP_STEPS = 150          # pasos que tarda en acelerar (más = arranque más suave; sin rampa se salta pasos)
STEPPER_FULL_STEP = True         # True: paso completo (doble recorrido y fuerza); False: medio paso (más suave)
STEPPER_BLOCK_DEG = 500           # grados que gira un bloque SIN recorrido propio (respaldo; la IA ya manda el suyo)
#   Los bloques de la línea de tiempo llevan su recorrido (0-1200°) elegido en la interfaz.
STEPPER_HOME_ON_STOP = True       # al Detener o al terminar la secuencia el motor se estaciona en la punta izquierda (0°)
STEPPER_RANGE_DEG = 1200          # recorrido total de punta a punta: 0° = punta izquierda, 1200° = punta derecha
#   La posición se guarda en posicion.json al detenerse y se recupera al encender.
#   Si giras el anillo a mano con el ESP32 apagado, déjalo en la punta izquierda y borra posicion.json.
#   Ej.: izq→der 1200° va de la punta izquierda a la derecha; der→izq 1200° regresa.
# Duración: cada bloque reparte sus grados en lo que dura el bloque (bloque corto = más rápido,
# largo = más lento), sin pasar nunca de la velocidad máxima (STEPPER_STEP_MS por paso).
STEPPER_FINISH_SWEEP = True       # bloque demasiado corto aun a velocidad máxima:
#   True = al acabar el bloque sigue a velocidad máxima hasta completar sus grados; False = se detiene con el bloque
STEPPER_DEBUG = True              # imprime por USB cada movimiento (dirección, grados, duración real)
STEPPER_LTR_CLOCKWISE = True      # cámbialo a False si "izquierda -> derecha" gira al revés

# ---------------------------------------------------------------- Servo de los difusores
SERVO_PIN = 21            # GPIO21, cable naranja
SERVO_FREQ = 50           # Hz
SERVO_MIN_US = 500        # pulso para 0° (ajusta si el servo no llega al tope)
SERVO_MAX_US = 2700       # pulso del valor 180 de la escala anterior
SERVO_REAL_180 = 175      # valor de la escala anterior que ya da los 180° reales:
#   la entrada 0-180 de la interfaz se reparte en 0-175 de esa escala (180 -> pulso de ~2639 µs)
SERVO_MIN_ANGLE = 0       # límite inferior permitido (protege la mecánica)
SERVO_MAX_ANGLE = 180     # límite superior permitido
SERVO_REST_ANGLE = 90     # posición al arrancar y al detener

# ---------------------------------------------------------------- Difusores (4 humidificadores ACEBOTT)
# OJO: en el ESP32 clásico los GPIO34, 35, 36 y 39 son SOLO ENTRADA y no pueden
# encender un humidificador. El difusor que quede en uno de esos pines se ignora
# (se avisa por consola). Cámbialo por un pin libre con salida, p. ej. 4, 18, 21, 22 o 23.
HUMIDIFIER_PINS = [23, 22, 33, 25]     # difusor 1, 2, 3, 4 -> S de cada humidificador (None = desactivado)
# Difusor 2 reparado y de vuelta en GPIO22 (2026-11-28). Uso con la IA: 1 = cítrico, 2 = mar, 3 y 4 = humo/viento.
# Los ACEBOTT funcionan como su botón: echan vapor MIENTRAS el pin S está en BAJO (botón presionado)
# y paran al soltarlo (pin en ALTO). Por eso nivel activo en bajo.
HUMIDIFIER_MODE = "LEVEL"              # "LEVEL" = encendido mientras el pin esté activo; "PULSE" = un pulso prende/apaga
HUMIDIFIER_ACTIVE_HIGH = False         # False = encendido con el pin en BAJO (botón presionado)
HUMIDIFIER_PULSE_MS = 150              # solo modo "PULSE": duración del "botonazo" (pin a nivel bajo)
HUMIDIFIER_GAP_MS = 400                # espera mínima entre dos pulsos al mismo humidificador

# ---------------------------------------------------------------- ESP32-CAM por UART
# Se usa UART2 (pines RX2/TX2 de la placa). No uses TX0/RX0 (GPIO1/GPIO3):
# son los del cable USB y dejarías de poder programar el ESP32.
# Cables (más un GND común entre las dos placas):
#   GPIO17 (TX2) del ESP32  ->  GPIO33 de la ESP32-CAM (su RX)
#   GPIO16 (RX2) del ESP32  <-  GPIO32 de la ESP32-CAM (su TX)
# La red WiFi de la cámara se manda desde la interfaz (orden "cam_wifi") y la guarda la cámara.
CAM_ENABLED = True        # False si la cámara no está conectada
CAM_UART_ID = 2  # UART2 del ESP32
CAM_TX_PIN = 17           # GPIO17 (TX2) -> GPIO33 de la ESP32-CAM
CAM_RX_PIN = 16           # GPIO16 (RX2) <- GPIO32 de la ESP32-CAM
CAM_BAUDRATE = 115200     # debe coincidir con UART_BAUDRATE en firmware/esp32cam/config.py

# ---------------------------------------------------------------- LED de estado
LED_PIN = 2               # LED azul de la placa ESP32 DevKit; None para desactivarlo

# ---------------------------------------------------------------- Bucle de control
CONTROL_PERIOD_MS = 20  # ms entre vueltas del bucle de control (main.py)
