# ============================================
# Proyecto: SafeDrop IA
# Archivo: servo_mqtt.py
# Objetivo: Probar movimiento del servo SG90 por MQTT.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# Proyecto: SafeDrop | Equipo 09
# Objetivo: Prueba unitaria SG90 por MQTT con reconexion y pulsos calibrados.
# Integrantes: Alan Medina Rivas - 23240426; Victor Hugo Ojeda Cabrera - 23240390
# Sistemas Programables - ISC TecNM Leon | ago-dic-2026
# SafeDrop - Equipo 09 | Prueba unitaria SG90 por MQTT
# GPIO23, PWM 50 Hz. Alimentacion externa regulada 5 V y GND comun.
# Probar primero SIN el mecanismo de la puerta acoplado.
import network
import time
import machine
import ubinascii
from machine import Pin, PWM
from umqtt.simple import MQTTClient, MQTTException
from config import WIFI_SSID, WIFI_PASSWORD, BROKER_IP

TOPICO = b"safedrop/puerta/cmd"
ESTADO = b"safedrop/estado/puerta"
CLIENT_ID = b"sd_servo_" + ubinascii.hexlify(machine.unique_id())
KEEPALIVE = 60
PING_MS = 20000
REINTENTO_MS = 3000

# Recorrido confirmado para SafeDrop: 1500 -> 2200 us.
# Ajustar estos dos valores SOLO tras probar el recorrido sin carga.
PULSO_CERRADO_US = 1500
PULSO_ABIERTO_US = 2200
servo = PWM(Pin(23), freq=50, duty_u16=0)
wlan = network.WLAN(network.STA_IF)
cliente = None


def mover(pulso_us):
    if not 1000 <= pulso_us <= 2200:
        raise ValueError("Pulso fuera del rango inicial de prueba")
    servo.duty_ns(pulso_us * 1000)
    print("Pulso del servo:", pulso_us, "us")


def conectar_wifi():
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        for _ in range(20):
            if wlan.isconnected():
                break
            time.sleep_ms(1000)
    if not wlan.isconnected():
        raise OSError("No se conecto al WiFi")
    print("WiFi conectado:", wlan.ifconfig()[0])


def recibir_mensaje(topico, mensaje):
    if topico != TOPICO:
        return
    mensaje = mensaje.strip().upper()
    if mensaje == b"ABRIR":
        mover(PULSO_ABIERTO_US)
        print("Orden ABRIR ejecutada")
        cliente.publish(ESTADO, b"ABIERTA")
    elif mensaje == b"CERRAR":
        mover(PULSO_CERRADO_US)
        print("Orden CERRAR ejecutada")
        cliente.publish(ESTADO, b"CERRADA")
    else:
        print("Comando ignorado:", mensaje)


def cerrar_cliente(c):
    if c is not None:
        try:
            if c.sock is not None:
                c.sock.close()
        except Exception:
            pass


def iniciar():
    global cliente
    try:
        # Solo al arrancar, nunca en cada reconexion MQTT.
        mover(PULSO_CERRADO_US)
        while True:
            try:
                conectar_wifi()
                cliente = MQTTClient(CLIENT_ID, BROKER_IP, port=1883,
                                     keepalive=KEEPALIVE)
                cliente.set_callback(recibir_mensaje)
                cliente.connect(clean_session=True)
                cliente.subscribe(TOPICO)
                print("MQTT conectado")
                print("Esperando ABRIR o CERRAR...")
                ultimo_ping = time.ticks_ms()
                while True:
                    if not wlan.isconnected():
                        raise OSError("WiFi desconectado")
                    cliente.check_msg()
                    ahora = time.ticks_ms()
                    if time.ticks_diff(ahora, ultimo_ping) >= PING_MS:
                        cliente.ping()
                        ultimo_ping = ahora
                        print("PING MQTT enviado")
                    time.sleep_ms(100)
            except (OSError, MQTTException) as error:
                print("Conexion perdida:", repr(error))
                print("Reintentando MQTT en 3 segundos...")
                cerrar_cliente(cliente)
                cliente = None
                time.sleep_ms(REINTENTO_MS)
    except KeyboardInterrupt:
        print("Prueba detenida")
    finally:
        cerrar_cliente(cliente)
        servo.deinit()


iniciar()
