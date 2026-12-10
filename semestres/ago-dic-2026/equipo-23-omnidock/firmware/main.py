# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  main.py
# Objetivo: Firmware principal para lectura, control y telemetría MQTT.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

import network
import socket
import uselect
import time
import ujson
import machine
from umqtt.simple import MQTTClient

# Importación adaptada a la nueva estructura de carpetas
from hal.dispositivos import (
    RampaBarreras, SensorDigital, ServoSeguro,
    MotorTraccion, ReproductorDFPlayer, LectorHuellaAS608
)
import config 

try:
    machine.freq(240000000)
except Exception:
    pass

WIFI_SSID = config.WIFI_SSID
WIFI_PASS = config.WIFI_PASS
MQTT_BROKER = config.MQTT_BROKER
MQTT_USER = getattr(config, "MQTT_USER", None)
MQTT_PASS = getattr(config, "MQTT_PASS", None)
CLIENT_ID = "OmniDock_ESP32_Main_Eq23"

TOPIC_MONEDA = b"omnidock/sensor/moneda"
TOPIC_BILLETE_IN = b"omnidock/sensor/billete_in"
TOPIC_HUELLA = b"omnidock/sensor/huella"
TOPIC_PUERTA_ESTADO = b"omnidock/sensor/puerta"
TOPIC_CMD_PUERTA = b"omnidock/actuador/puerta/cmd"
TOPIC_CMD_MOTOR = b"omnidock/actuador/motor/cmd"
TOPIC_CMD_AUDIO = b"omnidock/actuador/audio/cmd"
TOPIC_CMD_HUELLA = b"omnidock/actuador/huella/cmd"
TOPIC_CMD_LUZ = b"omnidock/actuador/luz/cmd"  # ON / OFF (calibrar.py la usa para las fotos de vacío)

# Monedas y ranura de billetes: barreras infrarrojas de 5 mm (LED IR negro con 100 ohm
# y fototransistor transparente con 100 kohm a 3.3 V; haz libre = 0, haz cortado = 1)
CORTADO_EN_ALTO = getattr(config, "BARRERA_CORTADA_EN_ALTO", True)
# Riel de 4 ventanas: barrera 0 antes de la ventana de $1 (GPIO 13), 1 entre $1 y $2 (14),
# 2 entre $2 y $5 (26), 3 entre $5 y $10 (34).
rampa = RampaBarreras((13, 14, 26, 34), espera_ms=getattr(config, "ESPERA_MONEDA_MS", 500),
                      cortado_en_alto=CORTADO_EN_ALTO)
# Luz de cámara: 3 LEDs blancos en GPIO 23, solo mientras hay billete. En la alcancía cada
# LED va de 5 V con 220 ohm y sus patas negativas al GPIO 23, así que prenden con 0
# (LUZ_ENCENDIDA_EN_BAJO = True en config.py). luz_camara.value(1) siempre los prende.
class _LuzCamara:
    """value(1) = prendidos, value(0) = apagados, sin importar cómo esté cableado.
    LUZ_ENCENDIDA_EN_BAJO = True si los LED prenden con el pin en 0 (LED hacia el GPIO
    o transistor PNP)."""
    def __init__(self, pin_num, en_bajo):
        self.en_bajo = en_bajo
        self.pin = machine.Pin(pin_num, machine.Pin.OUT, value=1 if en_bajo else 0)
    def value(self, v):
        self.pin.value((0 if v else 1) if self.en_bajo else (1 if v else 0))

luz_camara = _LuzCamara(23, getattr(config, "LUZ_ENCENDIDA_EN_BAJO", False))
# Encendido a mano (comando ON): se apaga solo a los 5 min por si calibrar.py se cierra a medias
luz_manual = {"hasta": None}
time.sleep_ms(50)

ir_billete = SensorDigital(
    pin_num=32,
    pull_up=not CORTADO_EN_ALTO,
    activo_bajo=not CORTADO_EN_ALTO,
    debounce_ms=1500,
    umbral_v=getattr(config, "UMBRAL_IR_BILLETE_V", 1.00),
    margen_min_v=getattr(config, "MARGEN_IR_BILLETE_V", 0.90)  # reposo ~0.8 V, con billete ~2.6 V (pull-up de 10 kohm)
)
reed_puerta = SensorDigital(pin_num=15, debounce_ms=400)
servo_puerta = ServoSeguro(pin_num=2)
motor_billete = MotorTraccion(pin_in1=18, pin_in2=19, pin_ena=21)
audio = ReproductorDFPlayer(uart_id=1, tx_pin=27, rx_pin=25)
huella = LectorHuellaAS608(uart_id=2, tx_pin=5, rx_pin=4)

MAPA_PISTAS_MONEDAS = {1: 1, 2: 2, 5: 3, 10: 4}
PISTA_BOVEDA_ABIERTA = 14  # "Acceso autorizado... ingresa en la página el dinero que retiraste"
estado_puerta_anterior = -1
client = None
wdt = None  # watchdog; se crea en main()

# Ajustes físicos (ver config.py); valores por defecto si faltan
ESPERA_ENTRADA_BILLETE = getattr(config, "ESPERA_ENTRADA_BILLETE", 0.60)
TIEMPO_ARRASTRE_FOTO = getattr(config, "TIEMPO_ARRASTRE_FOTO", 0.50)
VELOCIDAD_ARRASTRE_FOTO = getattr(config, "VELOCIDAD_ARRASTRE_FOTO", 1023)
ESPERA_CIERRE_MS = getattr(config, "ESPERA_CIERRE_MS", 2000)
ESPERA_SIN_ABRIR_MS = getattr(config, "ESPERA_SIN_ABRIR_MS", 20000)

# Motor de billetes sin bloquear el programa: se apaga solo a la hora indicada
motor_estado = {"hasta": None, "audio_al_terminar": None}

# Un billete a la vez. El sensor de la ranura sigue viendo el billete mientras se
# decide: sin esto lo volvía a jalar cada 1.5 s y se salía de la cámara.
# Si al encender el haz de GPIO 32 ya está cortado o desalineado, arranca en
# espera_libre=True para no disparar un billete falso al prender la placa.
billete = {"activo": False, "ts": 0, "espera_libre": ir_billete.detectando(), "ts_libre": 0, "ts_ocupado": 0}
# Con billete el receptor marca ~2.5 V; la luz del cuarto llega a ~1.8 V. Solo se recalibra
# (cambio de luz) si el voltaje está por debajo de esto, NUNCA con un billete puesto.
V_MAX_RECALIBRAR = getattr(config, "V_MAX_RECALIBRAR_IR", 2.0)
TIEMPO_PASO_FOTO = getattr(config, "TIEMPO_PASO_FOTO", 0.16)
ESPERA_RESPUESTA_MS = getattr(config, "ESPERA_RESPUESTA_MS", 60000)

def revisar_billete():
    ahora = time.ticks_ms()
    if billete["espera_libre"]:
        # No se acepta otro billete hasta que la ranura quede libre medio segundo
        # (por ejemplo, hasta que retiren el billete devuelto).
        if not ir_billete.detectando():
            billete["ts_ocupado"] = 0
            if billete["ts_libre"] == 0:
                billete["ts_libre"] = ahora
            elif time.ticks_diff(ahora, billete["ts_libre"]) > 500:
                billete["espera_libre"] = False
                billete["ts_libre"] = 0
            return
        billete["ts_libre"] = 0
        if billete["ts_ocupado"] == 0:
            billete["ts_ocupado"] = ahora
        elif time.ticks_diff(ahora, billete["ts_ocupado"]) > 3000:
            billete["ts_ocupado"] = ahora
            v = ir_billete.voltaje()
            if v < V_MAX_RECALIBRAR:
                print("[BILLETE] Cambió la luz de la ranura ({:.2f} V): se recalibra.".format(v))
                ir_billete.recalibrar()
            else:
                print("[BILLETE] Retira el billete de la ranura ({:.2f} V).".format(v))
    elif billete["activo"] and motor_estado["hasta"] is None and time.ticks_diff(ahora, billete["ts"]) > ESPERA_RESPUESTA_MS:
        print("[BILLETE] El servidor no respondió: se devuelve.")
        mover_motor("REJECT", 2.0, audio_al_terminar=6)

def mover_motor(accion, duracion_s, audio_al_terminar=None):
    if accion == "PULL":
        motor_billete.arrastrar_billete()
    else:
        motor_billete.expulsar_billete()
    motor_estado["hasta"] = time.ticks_add(time.ticks_ms(), int(duracion_s * 1000))
    motor_estado["audio_al_terminar"] = audio_al_terminar

def revisar_motor():
    if motor_estado["hasta"] is not None and time.ticks_diff(time.ticks_ms(), motor_estado["hasta"]) >= 0:
        motor_billete.detener()
        if luz_manual["hasta"] is None:
            luz_camara.value(0)  # apaga los 3 LEDs blancos al terminar de guardar/devolver el billete
        motor_estado["hasta"] = None
        billete["activo"] = False
        billete["espera_libre"] = True
        billete["ts_libre"] = 0
        billete["ts_ocupado"] = 0
        if motor_estado["audio_al_terminar"]:
            audio.reproducir_pista(motor_estado["audio_al_terminar"])
            motor_estado["audio_al_terminar"] = None

# Estado del acceso a la bóveda para el cierre automático
acceso = {"ts": 0, "puerta_se_abrio": False, "ts_cerrada": 0}

def abrir_boveda():
    """Libera el seguro y arranca el conteo para volver a trabarlo solo."""
    servo_puerta.abrir()
    acceso["ts"] = time.ticks_ms()
    acceso["puerta_se_abrio"] = False
    acceso["ts_cerrada"] = 0

def revisar_cierre_automatico():
    """Vuelve a trabar la puerta: 2 s después de cerrarla, o a los 20 s si nadie la abrió.
    Nunca se traba con la puerta abierta (el brazo chocaría con el gancho)."""
    if not servo_puerta.abierto:
        return
    ahora = time.ticks_ms()
    puerta_abierta = (reed_puerta.estado_crudo() == 1)
    if puerta_abierta:
        acceso["puerta_se_abrio"] = True
        acceso["ts_cerrada"] = 0
        return
    if acceso["puerta_se_abrio"]:
        if acceso["ts_cerrada"] == 0:
            acceso["ts_cerrada"] = ahora
        elif time.ticks_diff(ahora, acceso["ts_cerrada"]) > ESPERA_CIERRE_MS:
            servo_puerta.cerrar()
            print("[BOVEDA] Puerta cerrada: seguro activado automáticamente.")
    elif time.ticks_diff(ahora, acceso["ts"]) > ESPERA_SIN_ABRIR_MS:
        servo_puerta.cerrar()
        print("[BOVEDA] Nadie abrió la puerta: seguro activado de nuevo.")
        # el reed no cambió, así que nadie más avisa al dashboard que ya está cerrada
        if client:
            try:
                client.publish(TOPIC_PUERTA_ESTADO, ujson.dumps({"abierta": False, "alerta": False}).encode())
            except Exception:
                pass

def conectar_wifi():
    global WIFI_SSID, WIFI_PASS, MQTT_BROKER
    wlan = network.WLAN(network.STA_IF)
    wlan.active(False)
    time.sleep(0.3)
    wlan.active(True)

    redes = getattr(config, "REDES", [
        {"ssid": WIFI_SSID, "pass": WIFI_PASS, "broker": MQTT_BROKER}
    ])

    try:
        visibles = {r[0].decode("utf-8", "ignore") for r in wlan.scan()}
    except Exception:
        visibles = set()

    # Prioriza primero las redes que sí están presentes en el lugar actual
    candidatas = [r for r in redes if r["ssid"] in visibles] or redes

    for red in candidatas:
        ssid = red["ssid"]
        clave = red["pass"]
        broker = red["broker"]
        print("[WIFI] Probando conexión a:", ssid)
        try:
            wlan.connect(ssid, clave)
        except Exception:
            continue
        intentos = 0
        while not wlan.isconnected() and intentos < 14:
            time.sleep(0.5)
            intentos += 1
        if wlan.isconnected():
            WIFI_SSID, WIFI_PASS, MQTT_BROKER = ssid, clave, broker
            print("[WIFI] Conectado a", ssid, "| IP:", wlan.ifconfig()[0], "| Broker:", MQTT_BROKER)
            return True
        print("[WIFI] No conectó a", ssid, "-> pasando a la siguiente red...")
        try:
            wlan.disconnect()
        except Exception:
            pass
        time.sleep(0.3)

    print("[WIFI] Sin red Wi-Fi disponible -> Iniciando en MODO AUTONOMO LOCAL (sin MQTT).")
    return False

def callback_mqtt(topic, msg):
    comando = msg.decode("utf-8")
    print("[MQTT CMD]", topic, "->", comando)

    if topic == TOPIC_CMD_PUERTA:
        if comando == "OPEN":
            abrir_boveda()
            audio.reproducir_pista(PISTA_BOVEDA_ABIERTA)
        elif comando == "CLOSE":
            # con la puerta abierta el brazo quedaría atravesado y la puerta ya no cerraría
            if reed_puerta.estado_crudo() == 1:
                print("[BOVEDA] CLOSE ignorado: la puerta está abierta. Se trabará sola al cerrarla.")
            else:
                servo_puerta.cerrar()

    elif topic == TOPIC_CMD_MOTOR:
        if comando == "PULL":
            mover_motor("PULL", 2.5)
        elif comando == "REJECT":
            mover_motor("REJECT", 2.0, audio_al_terminar=6)
        elif comando == "STEP":
            # avance corto y exacto para otra foto
            if billete["activo"] and motor_estado["hasta"] is None:
                motor_billete.arrastrar_billete(velocidad=VELOCIDAD_ARRASTRE_FOTO)
                time.sleep(min(TIEMPO_PASO_FOTO, 0.3))
                motor_billete.detener()
        elif comando == "HOLD":
            # mantiene vivo el billete durante la calibración sin alterar el límite de 60 s
            if billete["activo"]:
                billete["ts"] = time.ticks_ms()
        elif comando == "STOP":
            motor_billete.detener()
            motor_estado["hasta"] = None

    elif topic == TOPIC_CMD_LUZ:
        if comando == "ON":
            luz_camara.value(1)
            luz_manual["hasta"] = time.ticks_add(time.ticks_ms(), 300000)
        elif comando == "OFF":
            luz_manual["hasta"] = None
            if not billete["activo"]:
                luz_camara.value(0)

    elif topic == TOPIC_CMD_AUDIO:
        try:
            datos = ujson.loads(comando)
            if "pistas" in datos:
                # frase armada, p. ej. el monto retirado; "ms" = duración de cada pista
                audio.reproducir_secuencia(datos["pistas"], datos.get("ms"))
            else:
                audio.reproducir_pista(int(datos.get("pista", 1)))
        except (ValueError, TypeError):
            pass

    elif topic == TOPIC_CMD_HUELLA:
        try:
            datos = ujson.loads(comando)
            nuevo_id = int(datos.get("registrar_id", 1))
            exito = huella.registrar_huella(nuevo_id, alimentar=(wdt.feed if wdt else None))
            if client:
                client.publish(TOPIC_HUELLA, ujson.dumps({
                    "evento": "registro",
                    "id": nuevo_id,
                    "exito": exito
                }).encode())
        except Exception as e:
            print("[HUELLA ERROR]", e)

def conectar_mqtt():
    global client
    client = None
    if wdt:
        wdt.feed()
    # Comprobación 100% no bloqueante (0.4 s) con uselect.poll para que un broker
    # apagado o sin ARP jamás congele los sensores ni dispare el Watchdog.
    s = socket.socket()
    s.setblocking(False)
    try:
        try:
            s.connect((MQTT_BROKER, 1883))
        except OSError:
            pass
        poller = uselect.poll()
        poller.register(s, uselect.POLLOUT | uselect.POLLERR | uselect.POLLHUP)
        ev = poller.poll(400)
        if not ev or (ev[0][1] & (uselect.POLLERR | uselect.POLLHUP)) or not (ev[0][1] & uselect.POLLOUT):
            raise OSError("Broker MQTT no disponible")
    finally:
        s.close()
    if wdt:
        wdt.feed()
    nuevo = MQTTClient(CLIENT_ID, MQTT_BROKER, port=1883, user=MQTT_USER, password=MQTT_PASS, keepalive=60)
    nuevo.set_callback(callback_mqtt)
    nuevo.connect()
    for t in [TOPIC_CMD_PUERTA, TOPIC_CMD_MOTOR, TOPIC_CMD_AUDIO, TOPIC_CMD_HUELLA, TOPIC_CMD_LUZ]:
        nuevo.subscribe(t)
    client = nuevo
    print("[MQTT] Conectado al broker Mosquitto:", MQTT_BROKER)

def main():
    global estado_puerta_anterior, wdt, client
    hay_wifi = conectar_wifi()
    if hay_wifi:
        try:
            conectar_mqtt()
        except Exception as e:
            print("[MQTT] No se encontró el broker en", MQTT_BROKER, "- Continuando en modo autónomo:", e)
    # Watchdog de 30 s: protege contra bloqueos reales sin reiniciar durante operaciones largas.
    wdt = machine.WDT(timeout=30000)
    print("[OMNIDOCK] ¡Sistema listo! Esperando monedas, billetes o huella...")

    ultimo_chequeo_huella = 0
    ultimo_ping = time.ticks_ms()
    ultimo_reintento_mqtt = time.ticks_ms()

    while True:
        wdt.feed()
        try:
            if client:
                client.check_msg()
                if time.ticks_diff(time.ticks_ms(), ultimo_ping) > 25000:
                    ultimo_ping = time.ticks_ms()
                    client.ping()
            elif hay_wifi and time.ticks_diff(time.ticks_ms(), ultimo_reintento_mqtt) > 60000:
                ultimo_reintento_mqtt = time.ticks_ms()
                try:
                    conectar_mqtt()
                except Exception:
                    pass

            valor_moneda = rampa.leer_moneda()
            if valor_moneda:
                print(f"[MONEDA] Detectada moneda de ${valor_moneda}")
                audio.reproducir_pista(MAPA_PISTAS_MONEDAS[valor_moneda])
                if client:
                    client.publish(TOPIC_MONEDA, ujson.dumps({
                        "valor": valor_moneda,
                        "ts": time.ticks_ms()
                    }).encode())

            if not billete["activo"] and not billete["espera_libre"] and ir_billete.activo():
                billete["activo"] = True
                billete["ts"] = time.ticks_ms()
                luz_camara.value(1)  # enciende los 3 LEDs blancos solo mientras pasa el billete
                print("[BILLETE] Detectado en ranura. Sujetando para cámara...")
                time.sleep(ESPERA_ENTRADA_BILLETE)
                # solo lo justo para dejarlo bajo la cámara; la llanta lo sigue sujetando
                motor_billete.arrastrar_billete(velocidad=VELOCIDAD_ARRASTRE_FOTO)
                time.sleep(TIEMPO_ARRASTRE_FOTO)
                motor_billete.detener()
                if client:
                    client.publish(TOPIC_BILLETE_IN, ujson.dumps({
                        "detectado": 1,
                        "ts": time.ticks_ms()
                    }).encode())
                else:
                    # Modo autónomo sin servidor MQTT conectado: espera 1 s y guarda el billete completo
                    time.sleep(1.0)
                    mover_motor("PULL", 2.5, audio_al_terminar=5)

            ahora = time.ticks_ms()
            # leer la huella solo cuando el motor no está girando
            if motor_estado["hasta"] is None and not billete["activo"] and time.ticks_diff(ahora, ultimo_chequeo_huella) > 300:
                ultimo_chequeo_huella = ahora
                resultado_huella = huella.verificar_dedo()
                if resultado_huella is not None:
                    if resultado_huella >= 0:
                        print(f"[HUELLA] Acceso autorizado a Usuario ID #{resultado_huella}")
                        abrir_boveda()
                        audio.reproducir_pista(PISTA_BOVEDA_ABIERTA)
                        if client:
                            client.publish(TOPIC_HUELLA, ujson.dumps({
                                "id": resultado_huella,
                                "acceso": True
                            }).encode())
                    else:
                        print("[HUELLA] Huella NO registrada. Acceso denegado.")
                        audio.reproducir_pista(8)
                        if client:
                            client.publish(TOPIC_HUELLA, ujson.dumps({
                                "id": -1,
                                "acceso": False
                            }).encode())
                    # no hace falta esperar: el lector no repite hasta que quiten el dedo

            estado_actual = reed_puerta.estado_crudo()
            if estado_actual != estado_puerta_anterior:
                estado_puerta_anterior = estado_actual
                abierta = (estado_actual == 1)
                alerta_intrusion = abierta and (not servo_puerta.abierto)
                if alerta_intrusion:
                    print("[ALERTA] ¡Apertura forzada detectada!")
                    audio.reproducir_pista(8)
                if client:
                    client.publish(TOPIC_PUERTA_ESTADO, ujson.dumps({
                        "abierta": abierta,
                        "alerta": alerta_intrusion
                    }).encode())

            revisar_cierre_automatico()
            revisar_motor()
            audio.atender()
            if luz_manual["hasta"] is not None and time.ticks_diff(time.ticks_ms(), luz_manual["hasta"]) >= 0:
                luz_manual["hasta"] = None
                if not billete["activo"]:
                    luz_camara.value(0)
            revisar_billete()

            time.sleep(0.02)

        except OSError as err:
            # se cayó la red o el broker: se reintenta sin detener sensores ni motor
            print("[RED] Error de conexión:", err)
            client = None
            time.sleep(1)
            if hay_wifi:
                try:
                    conectar_mqtt()
                except Exception:
                    pass
        except Exception as err:
            # cualquier otro error se reporta y el programa sigue (antes se detenía todo)
            print("[ERROR]", repr(err))
            time.sleep(0.5)

if __name__ == "__main__":
    main()