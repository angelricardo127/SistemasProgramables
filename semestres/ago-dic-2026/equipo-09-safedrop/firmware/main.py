# ============================================
# Proyecto:  SafeDrop
# Archivo:   main.py
# Objetivo:  Integrar PIR, LDR, HC-SR04, rele, buzzer, SG90 y HX711 por MQTT.
# Equipo:    09
# Integrantes:
#   Alan Medina Rivas - 23240426
#   Victor Hugo Ojeda Cabrera - 23240390
# Materia:   Sistemas Programables - ISC TecNM Leon
# Semestre:  ago-dic-2026
# ============================================

# Integracion de PIR, LDR, HC-SR04, rele, buzzer y SG90.
# HX711 integrado: tara al iniciar y peso en gramos por MQTT.
# PIR + oscuridad -> rele: iluminacion de bajo voltaje durante las pruebas.
# HC-SR04 -> evento de proximidad + pitido de buzzer.
# MQTT -> SG90 con reto firmado V5; rele y buzzer conservan su interfaz.
# HX711: usa la misma libreria hx711.py de la prueba unitaria exitosa.
# El QR se valida en el servidor. No se aceptan las ordenes ABRIR/CERRAR antiguas.
print(">>> ARRANCANDO SAFEDROP IA <<<")
import network
import time
import machine
import ubinascii
from machine import Pin, PWM, ADC, time_pulse_us
from umqtt.simple import MQTTClient, MQTTException
from config import WIFI_SSID, WIFI_PASSWORD, BROKER_IP
from seguro import Reto, firma, deposito_vigente
try:
    from config import SERVO_KEY_HEX
    reto_servo = Reto(ubinascii.unhexlify(SERVO_KEY_HEX))
except Exception:
    reto_servo = None
    print("Servo deshabilitado: falta clave privada valida")

# HX711: configuracion confirmada por la prueba unitaria del equipo.
# Requiere en la ESP32 el MISMO hx711.py usado en esa prueba:
# HX711(dout=32, pd_sck=33, gain=128) y sensor.read().
HX711_HABILITADO = True
HX711_DT_GPIO = 32
HX711_SCK_GPIO = 33
HX711_GAIN = 128
HX711_FACTOR = 385.56       # Cuentas RAW por gramo; provisional, medido con 597 g.
HX711_TARA_MUESTRAS = 20
HX711_TARA_ESPERA_S = 3     # Mantener plataforma VACIA al arrancar.
HX711_LECTURAS_FILTRO = 5
HX711_MIN_VALIDAS = 3
HX711_MIN_G = -15.0      # Tolerancia provisional a deriva negativa; no recortar a cero.
HX711_MAX_G = 5000.0
HX711_TIMEOUT_MS = 500
# Referencia previa: dos muestras filtradas consecutivas, recientes y estables.
REFERENCIA_MAX_EDAD_MS = 6000
REFERENCIA_ESTABILIDAD_G = 5.0

# GPIO del ESP32 de control, sin cambios respecto a pruebas previas.
pir = Pin(27, Pin.IN)
ldr = ADC(Pin(34))
ldr.atten(ADC.ATTN_11DB)
trig = Pin(18, Pin.OUT, value=0)
echo = Pin(19, Pin.IN)

# Modulo de rele activo en LOW; canal 1, GPIO26.
RELE_ON = 0
RELE_OFF = 1
rele = Pin(26, Pin.OUT, value=RELE_OFF)
buzzer = Pin(25, Pin.OUT, value=0)

# Alimentar el SG90 con 5 V adecuados y GND compartida.
# GPIO23 es solamente la SENAL PWM; no alimenta al motor.
servo = PWM(Pin(23), freq=50, duty_u16=0)

TOPICO_PIR = b"safedrop/sensores/pir"
TOPICO_LDR = b"safedrop/sensores/ldr"
TOPICO_DISTANCIA = b"safedrop/sensores/distancia"
TOPICO_PESO_RAW = b"safedrop/sensores/peso_raw"
TOPICO_PESO_G = b"safedrop/sensores/peso_g"
TOPICO_RELE_CMD = b"safedrop/rele/cmd"
TOPICO_BUZZER_CMD = b"safedrop/buzzer/cmd"
TOPICO_RETO = b"safedrop/v5/seguro/reto/solicitud"
TOPICO_RETO_RESP = b"safedrop/v5/seguro/reto/respuesta"
TOPICO_PUERTA_CMD = b"safedrop/v5/seguro/cmd"
TOPICO_SERVO_ACK = b"safedrop/v5/seguro/ack"
TOPICO_RELE_ESTADO = b"safedrop/estado/rele"
TOPICO_PUERTA_ESTADO = b"safedrop/estado/puerta"
TOPICO_OBJETO = b"safedrop/eventos/objeto"
TOPICO_QR = b"safedrop/eventos/qr"
TOPICO_PESO_CMD = b"safedrop/peso/cmd"
TOPICO_PESO_ESTADO = b"safedrop/estado/peso"
TOPICO_PAQUETE = b"safedrop/eventos/paquete"
TOPICO_PAQUETE_DATOS = b"safedrop/eventos/paquete_datos"
# Umbrales iniciales, ajustables tras las pruebas con masas conocidas.
PAQUETE_MIN_G = 20.0
PAQUETE_ESTABILIDAD_G = 5.0
PAQUETE_CONFIRMACIONES = 2
# En este LDR un ADC mas alto significa MENOS luz.
OSCURO_ON = 3000
OSCURO_OFF = 2500

# Mantener la iluminacion 30 segundos desde la ultima deteccion PIR.
TIEMPO_FOCO_MS = 30000

# Umbrales iniciales de mesa; ajustar al instalar.
OBJETO_CERCA_CM = 17
OBJETO_LIBRE_CM = 18  # Histeresis: confirmar zona libre en montaje.
LECTURAS_CONFIRMACION = 2

# Pulsos comprobados en la prueba unitaria del servo.
PULSO_CERRADO_US = 1400
PULSO_ABIERTO_US = 1600
# Bloqueo del seguro (no mueve la puerta). Validar mecanismo sin manos cerca.
TIEMPO_BLOQUEO_MS = 10000

CLIENT_ID = b"sd_control_" + ubinascii.hexlify(machine.unique_id())
KEEPALIVE = 60
PING_MS = 20000
REINTENTO_MS = 3000
wlan = network.WLAN(network.STA_IF)
cliente = None

modo_rele = b"AUTO"
estado_puerta = "SIN_CALIBRAR"
tara_pendiente = False
ultimo_peso = None
ultimo_peso_ms = None
referencia_estable = False
base_entrega = None
paquete_confirmado = False
peso_candidato = None
muestras_paquete = 0
inicio_bloqueo = None
visita_entrega_v5 = None


def conectar_wifi():
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        for _ in range(20):
            if wlan.isconnected():
                break
            time.sleep(1)
    if not wlan.isconnected():
        raise OSError("No se pudo conectar WiFi")
    print("WiFi:", wlan.ifconfig()[0])


def publicar(cliente, topico, valor):
    cliente.publish(topico, str(valor).encode())


def cerrar_cliente(c):
    # Cerrar socket directamente si la conexion ya se perdio.
    if c is not None:
        try:
            if c.sock is not None:
                c.sock.close()
        except Exception:
            pass


def conectar_mqtt():
    global cliente
    conectar_wifi()
    c = MQTTClient(CLIENT_ID, BROKER_IP, port=1883, keepalive=KEEPALIVE)
    try:
        c.set_callback(recibir_mensaje)
        c.connect(clean_session=True)
        cliente = c  # Callback disponible durante la suscripcion.
        c.subscribe(TOPICO_RELE_CMD)
        c.subscribe(TOPICO_BUZZER_CMD)
        if reto_servo:
            reto_servo.invalidar()
            c.subscribe(TOPICO_RETO)
            c.subscribe(TOPICO_PUERTA_CMD)
        c.subscribe(TOPICO_QR)
        c.subscribe(TOPICO_PESO_CMD)
        return c
    except Exception:
        cerrar_cliente(c)
        cliente = None
        raise


def mediana(valores):
    ordenados = sorted(valores)
    n = len(ordenados)
    mitad = n // 2
    if n % 2:
        return ordenados[mitad]
    return (ordenados[mitad - 1] + ordenados[mitad]) / 2


def raw_valido(raw):
    # Descartar valores de saturacion y lecturas inexistentes.
    return raw is not None and -8388608 < raw < 8388607


def leer_hx711_seguro(sensor, dout, timeout_ms=HX711_TIMEOUT_MS):
    # El HX711 pone DT en LOW cuando tiene una conversion lista.
    # Evitar leer cuando no responde, para no bloquear el resto de SafeDrop.
    inicio = time.ticks_ms()
    while dout.value():
        if time.ticks_diff(time.ticks_ms(), inicio) >= timeout_ms:
            return None
        time.sleep_ms(10)
    try:
        return sensor.read(timeout_ms=timeout_ms)  # Biblioteca HX711 nueva.
    except Exception as error:
        print("HX711 error de lectura:", error)
        return None


def preparar_hx711():
    if not HX711_HABILITADO:
        return None, None, None
    try:
        from hx711 import HX711
        sensor = HX711(dout=HX711_DT_GPIO,
                       pd_sck=HX711_SCK_GPIO, gain=HX711_GAIN)
        dout = Pin(HX711_DT_GPIO, Pin.IN)
    except Exception as error:
        print("HX711 no disponible; revisar hx711.py:", error)
        return None, None, None

    print("HX711: DT=32, SCK=33, ganancia=128")
    print("Deja la plataforma VACIA para la tara...")
    time.sleep(HX711_TARA_ESPERA_S)

    lecturas = []
    for _ in range(HX711_TARA_MUESTRAS):
        raw = leer_hx711_seguro(sensor, dout)
        if raw_valido(raw):
            lecturas.append(raw)
        time.sleep_ms(100)

    if len(lecturas) < 15:
        print("HX711: tara insuficiente; se omite peso hasta reiniciar")
        return None, None, None
    # La mediana evita que un pico aislado desplace la tara.
    offset = mediana(lecturas)
    print("HX711 offset RAW:", offset)
    return sensor, dout, offset


def leer_peso_hx711(sensor, dout, offset):
    # Cinco conversiones independientes. Mediana: rechaza picos aislados
    # sin impedir un cambio real de peso al colocar o retirar un objeto.
    valores = []
    descartados = []
    for _ in range(HX711_LECTURAS_FILTRO):
        raw = leer_hx711_seguro(sensor, dout)
        if not raw_valido(raw):
            descartados.append((raw, "SIN_DATO" if raw is None else "SATURACION"))
            continue
        gramos = (raw - offset) / HX711_FACTOR
        if HX711_MIN_G <= gramos <= HX711_MAX_G:
            valores.append(raw)
        else:
            descartados.append((raw, round(gramos, 1)))
    if len(valores) < HX711_MIN_VALIDAS:
        print("HX711 diagnostico: validas", len(valores),
              "de", HX711_LECTURAS_FILTRO, "tara RAW", offset,
              "descartes (RAW, g/motivo):", descartados)
        return None, None
    raw_filtrado = mediana(valores)
    gramos = (raw_filtrado - offset) / HX711_FACTOR
    return round(raw_filtrado), round(gramos, 1)


def medir_distancia():
    trig.off()
    time.sleep_us(2)
    trig.on()
    time.sleep_us(10)
    trig.off()
    duracion = time_pulse_us(echo, 1, 30000)
    if duracion <= 0:
        return None
    cm = duracion / 58.0
    if cm < 2 or cm > 400:
        return None
    return round(cm, 2)


def pitido(duracion_ms=500):
    print("Buzzer ON:", duracion_ms, "ms")
    buzzer.on()
    try:
        time.sleep_ms(duracion_ms)
    finally:
        buzzer.off()
        print("Buzzer OFF")


def patron_buzzer(nombre):
    patrones = {
        "OBJETO": (500,),
        "AUTORIZADO": (150, 150),
        "RECHAZADO": (150, 150, 150),
        "PAQUETE": (1000,),
        "PERSONA": (80, 80, 80, 80),  # Aviso IA, no autoriza acceso.
    }
    duraciones = patrones.get(nombre, ())
    print("Buzzer evento:", nombre)
    for i, duracion in enumerate(duraciones):
        if i:
            time.sleep_ms(150)
        pitido(duracion)


def actualizar_referencia_peso(peso_g):
    global ultimo_peso, ultimo_peso_ms, referencia_estable
    ahora = time.ticks_ms()
    referencia_estable = (
        peso_g is not None and ultimo_peso is not None
        and ultimo_peso_ms is not None
        and 0 <= time.ticks_diff(ahora, ultimo_peso_ms) <= REFERENCIA_MAX_EDAD_MS
        and abs(peso_g - ultimo_peso) <= REFERENCIA_ESTABILIDAD_G
    )
    ultimo_peso = peso_g
    ultimo_peso_ms = ahora if peso_g is not None else None


def referencia_apertura():
    if tara_pendiente or not referencia_estable or ultimo_peso is None:
        return None
    if ultimo_peso_ms is None or not 0 <= time.ticks_diff(time.ticks_ms(), ultimo_peso_ms) <= REFERENCIA_MAX_EDAD_MS:
        return None
    return ultimo_peso


def reiniciar_entrega():
    global base_entrega, paquete_confirmado, peso_candidato, muestras_paquete, inicio_bloqueo
    global visita_entrega_v5
    visita_entrega_v5 = None
    inicio_bloqueo = None
    base_entrega = None
    paquete_confirmado = False
    peso_candidato = None
    muestras_paquete = 0


def detectar_paquete(peso_g):
    global paquete_confirmado, peso_candidato, muestras_paquete
    if estado_puerta != "ABIERTA" or base_entrega is None or paquete_confirmado:
        return False
    if peso_g is None or peso_g - base_entrega < PAQUETE_MIN_G:
        peso_candidato = None
        muestras_paquete = 0
        return False
    if peso_candidato is None or abs(peso_g - peso_candidato) > PAQUETE_ESTABILIDAD_G:
        peso_candidato = peso_g
        muestras_paquete = 1
    else:
        muestras_paquete += 1
    if muestras_paquete >= PAQUETE_CONFIRMACIONES:
        paquete_confirmado = True
        return True
    return False


def mover_servo(pulso_us):
    if pulso_us not in (PULSO_CERRADO_US, PULSO_ABIERTO_US):
        raise ValueError("Pulso fuera de calibracion")
    try:
        servo.duty_u16(int(pulso_us * 65535 / 20000))
        time.sleep_ms(700)
    finally:
        servo.duty_u16(0)
    print("Servo:", pulso_us, "us; PWM desactivado")


def programar_bloqueo():
    global inicio_bloqueo
    inicio_bloqueo = time.ticks_ms()
    print("Seguro: bloqueo automatico en 10 segundos")


def revisar_bloqueo():
    global estado_puerta
    if inicio_bloqueo is None or estado_puerta != "ABIERTA" or not paquete_confirmado:
        return False
    edad = None if ultimo_peso_ms is None else time.ticks_diff(time.ticks_ms(), ultimo_peso_ms)
    if not deposito_vigente(base_entrega, peso_candidato, ultimo_peso, edad,
                            PAQUETE_MIN_G, PAQUETE_ESTABILIDAD_G, REFERENCIA_MAX_EDAD_MS):
        cancelar_bloqueo("PESO_NO_CONFIRMADO")
        publicar(cliente, TOPICO_PAQUETE, "BLOQUEO_CANCELADO_PESO")
        return False
    if time.ticks_diff(time.ticks_ms(), inicio_bloqueo) < TIEMPO_BLOQUEO_MS:
        return False
    # No confundir el seguro ordenado con la posicion fisica de la puerta.
    mover_servo(PULSO_CERRADO_US)
    estado_puerta = "CERRADA"
    reiniciar_entrega()
    print("Seguro: bloqueo automatico ordenado")
    return True


def cancelar_bloqueo(motivo="CONEXION"):
    global inicio_bloqueo
    if inicio_bloqueo is not None:
        inicio_bloqueo = None
        # No rearmar automaticamente ni volver a registrar el mismo deposito.
        print("Bloqueo cancelado:", motivo, "; revisar seguro fisicamente")


def recibir_mensaje(topico, mensaje):
    global modo_rele, estado_puerta, tara_pendiente, base_entrega, visita_entrega_v5
    # Los mensajes de actuacion son sensibles a mayusculas y no se imprimen.
    if topico == TOPICO_RETO:
        if reto_servo and mensaje == b'RETO':
            cliente.publish(TOPICO_RETO_RESP, reto_servo.emitir(time.ticks_ms()))
        return
    if topico == TOPICO_PUERTA_CMD:
        if not reto_servo:
            return
        aceptada = reto_servo.aceptar(mensaje, time.ticks_ms(), time.ticks_diff)
        if aceptada is None:
            return
        orden, nonce, visita_id = aceptada
        estado_ack = b'RECHAZADA'
        if orden == b'ABRIR' and estado_puerta != "ABIERTA":
            referencia = referencia_apertura()
            if referencia is not None:
                reiniciar_entrega()
                base_entrega = referencia
                visita_entrega_v5 = visita_id.decode('ascii')
                mover_servo(PULSO_ABIERTO_US)
                estado_puerta = "ABIERTA"
                estado_ack = b'APERTURA_ORDENADA'
            else:
                estado_ack = b'SIN_REFERENCIA'
        elif orden == b'ABRIR':
            estado_ack = b'OCUPADA'
        elif orden == b'CERRAR':
            mover_servo(PULSO_CERRADO_US)
            estado_puerta = "CERRADA"
            reiniciar_entrega()
            estado_ack = b'CIERRE_ORDENADO'
        cuerpo = b'ACK|' + nonce + b'|' + visita_id + b'|' + estado_ack
        # Confirmacion de ejecucion PWM, no de posicion fisica.
        cliente.publish(TOPICO_SERVO_ACK, cuerpo + b'|' + firma(reto_servo.clave,cuerpo))
        publicar(cliente, TOPICO_PUERTA_ESTADO, estado_puerta)
        return
    mensaje = mensaje.strip().upper()
    print("MQTT RECIBIDO:", topico, mensaje)
    if topico == TOPICO_RELE_CMD:
        if mensaje in (b"AUTO", b"ON", b"OFF"):
            modo_rele = mensaje
            print("Modo rele:", modo_rele)

    elif topico == TOPICO_BUZZER_CMD:
        if mensaje == b"ON":
            pitido(1000)
        elif mensaje == b"OFF":
            buzzer.off()
        elif mensaje in (b"OBJETO", b"AUTORIZADO", b"RECHAZADO", b"PAQUETE", b"PERSONA"):
            patron_buzzer(mensaje.decode())

    elif topico == TOPICO_QR:
        # SIN_QR no es un rechazo: no emitir alarma por una imagen sin QR.
        if mensaje in (b"AUTORIZADO", b"RECHAZADO"):
            patron_buzzer(mensaje.decode())

    elif topico == TOPICO_PESO_CMD:
        if mensaje == b"TARA":
            if estado_puerta == "ABIERTA":
                print("Tara rechazada: cierra la puerta primero")
                publicar(cliente, TOPICO_PESO_ESTADO, "TARA_RECHAZADA_PUERTA_ABIERTA")
            else:
                tara_pendiente = True
                print("Tara solicitada: plataforma debe estar VACIA")



def iniciar():
    global modo_rele, estado_puerta, cliente, tara_pendiente, ultimo_peso
    cliente = None
    estado_rele = 0
    sensor_peso = None
    pin_hx711_dout = None
    offset_peso = None
    try:
        # Arranque seguro: sin energia en la salida del rele.
        rele.value(RELE_OFF)
        buzzer.off()
        servo.duty_u16(0)  # No mover la puerta hasta recibir una orden.
        modo_rele = b"AUTO"
        estado_puerta = "SIN_CALIBRAR"

        # Hacer tara ANTES de iniciar MQTT; plataforma vacia al encender.
        sensor_peso, pin_hx711_dout, offset_peso = preparar_hx711()
        actualizar_referencia_peso(None)
        print("Calentando PIR, 30 segundos...")
        time.sleep(30)

        estado_pir = pir.value()
        ultima_deteccion_pir = time.ticks_ms() if estado_pir else None
        ultimo_ping = time.ticks_ms()

        oscuro = False
        objeto_presente = False
        lecturas_cerca = 0
        lecturas_libre = 0
        ultima_lectura = time.ticks_add(time.ticks_ms(), -2000)
        puerta_publicada = estado_puerta

        while True:
            try:
                if cliente is None:
                    actualizar_referencia_peso(None)
                    cliente = conectar_mqtt()
                    ultimo_ping = time.ticks_ms()
                    print("MQTT conectado. SafeDrop integrado listo.")
                    print("Rele AUTO / Buzzer listo / Servo ABRIR-CERRAR")
                    print("Servo: CERRAR=1400 us, ABRIR=1600 us; solo orden autenticada")
                    # Republicar los estados sin mover el servo ni repetir fotos.
                    estado_pir = pir.value()
                    publicar(cliente, TOPICO_PIR, estado_pir)
                    publicar(cliente, TOPICO_RELE_ESTADO, estado_rele)
                    publicar(cliente, TOPICO_PUERTA_ESTADO, estado_puerta)
                    puerta_publicada = estado_puerta
                    ultima_lectura = time.ticks_add(time.ticks_ms(), -2000)

                if not wlan.isconnected():
                    raise OSError("WiFi desconectado")
                cliente.check_msg()
                ahora = time.ticks_ms()
                if time.ticks_diff(ahora, ultimo_ping) >= PING_MS:
                    cliente.ping()
                    ultimo_ping = ahora
                    print("PING MQTT enviado")

                if tara_pendiente:
                    tara_pendiente = False
                    if estado_puerta == "ABIERTA":
                        publicar(cliente, TOPICO_PESO_ESTADO, "TARA_RECHAZADA_PUERTA_ABIERTA")
                    else:
                        actualizar_referencia_peso(None)
                        nuevo_sensor, nuevo_pin, nuevo_offset = preparar_hx711()
                        if nuevo_offset is not None:
                            sensor_peso, pin_hx711_dout, offset_peso = nuevo_sensor, nuevo_pin, nuevo_offset
                            reiniciar_entrega()
                            publicar(cliente, TOPICO_PESO_ESTADO, "TARA_OK")
                        else:
                            publicar(cliente, TOPICO_PESO_ESTADO, "TARA_FALLIDA")
                        ahora = time.ticks_ms()

                nuevo_pir = pir.value()
                # Cada muestra de movimiento reinicia el tiempo de iluminacion.
                if nuevo_pir:
                    ultima_deteccion_pir = ahora
                if nuevo_pir != estado_pir:
                    estado_pir = nuevo_pir
                    publicar(cliente, TOPICO_PIR, estado_pir)
                    print("PIR:", estado_pir)

                if time.ticks_diff(ahora, ultima_lectura) >= 2000:
                    ultima_lectura = ahora
                    # Estado periodico del PIR, ademas de cambios inmediatos.
                    # YOLO sigue reaccionando solo al flanco ascendente.
                    publicar(cliente, TOPICO_PIR, estado_pir)
                    nivel_ldr = ldr.read()
                    publicar(cliente, TOPICO_LDR, nivel_ldr)

                    # Evaluar luz ambiental incluso con el rele encendido.
                    # Orientar el LDR lejos de la luz directa del foco.
                    if nivel_ldr >= OSCURO_ON:
                        oscuro = True
                    elif nivel_ldr <= OSCURO_OFF:
                        oscuro = False

                    distancia = medir_distancia()
                    if distancia is not None:
                        publicar(cliente, TOPICO_DISTANCIA, distancia)

                        if distancia <= OBJETO_CERCA_CM:
                            lecturas_cerca += 1
                            lecturas_libre = 0
                        elif distancia >= OBJETO_LIBRE_CM:
                            lecturas_libre += 1
                            lecturas_cerca = 0
                        else:
                            lecturas_cerca = 0
                            lecturas_libre = 0

                        if objeto_presente is False and lecturas_cerca >= LECTURAS_CONFIRMACION:
                            objeto_presente = True
                            publicar(cliente, TOPICO_OBJETO, "OBJETO_DETECTADO")
                            print("Objeto cercano:", distancia, "cm")
                            patron_buzzer("OBJETO")
                        elif objeto_presente is True and lecturas_libre >= LECTURAS_CONFIRMACION:
                            objeto_presente = False
                            publicar(cliente, TOPICO_OBJETO, "ZONA_LIBRE")
                    else:
                        lecturas_cerca = 0
                        lecturas_libre = 0

                    if sensor_peso is not None:
                        peso_raw, peso_g = leer_peso_hx711(
                            sensor_peso, pin_hx711_dout, offset_peso
                        )
                        if peso_raw is not None:
                            publicar(cliente, TOPICO_PESO_RAW, peso_raw)
                            publicar(cliente, TOPICO_PESO_G, peso_g)
                            print("HX711 RAW:", peso_raw, "Peso:", peso_g, "g")
                            actualizar_referencia_peso(peso_g)
                            if detectar_paquete(peso_g):
                                # Referencia real usada por la deteccion de deposito.
                                # Publicar datos antes del evento original, sin cambiarlo.
                                detalle = ('{"peso_base_g":%.2f,"peso_total_g":%.2f,"visita_id":"%s"}'
                                           % (base_entrega, peso_g, visita_entrega_v5 or ''))
                                publicar(cliente, TOPICO_PAQUETE_DATOS, detalle)
                                publicar(cliente, TOPICO_PAQUETE, "DEPOSITO_DETECTADO")
                                print("Deposito detectado; aumento de peso:", round(peso_g - base_entrega, 1), "g")
                                patron_buzzer("PAQUETE")
                                programar_bloqueo()
                        else:
                            actualizar_referencia_peso(None)
                            detectar_paquete(None)
                            print("HX711: muestra insuficiente o fuera de rango; no publicada")

                    print("PIR:", estado_pir, "LDR:", nivel_ldr,
                          "Distancia:", distancia)

                # Modo AUTO: oscuridad Y movimiento reciente.
                # La claridad apaga el foco sin esperar al temporizador PIR.
                movimiento_reciente = (
                    ultima_deteccion_pir is not None
                    and time.ticks_diff(ahora, ultima_deteccion_pir) < TIEMPO_FOCO_MS
                )
                if modo_rele == b"ON":
                    deseado = 1
                elif modo_rele == b"OFF":
                    deseado = 0
                else:
                    deseado = 1 if (movimiento_reciente and oscuro) else 0

                if deseado != estado_rele:
                    estado_rele = deseado
                    rele.value(RELE_ON if estado_rele else RELE_OFF)
                    publicar(cliente, TOPICO_RELE_ESTADO, estado_rele)
                    print("Rele:", "ON" if estado_rele else "OFF")

                revisar_bloqueo()

                if estado_puerta != puerta_publicada:
                    publicar(cliente, TOPICO_PUERTA_ESTADO, estado_puerta)
                    puerta_publicada = estado_puerta

                time.sleep_ms(100)

            except (OSError, MQTTException) as error:
                print("Conexion/error de E/S:", repr(error))
                # Rele y buzzer apagados durante la reconexion. No mover servo.
                cancelar_bloqueo()
                actualizar_referencia_peso(None)
                rele.value(RELE_OFF)
                buzzer.off()
                estado_rele = 0
                modo_rele = b"AUTO"
                oscuro = False
                ultima_deteccion_pir = None
                cerrar_cliente(cliente)
                cliente = None
                print("Reintentando conexion en 3 segundos...")
                time.sleep_ms(REINTENTO_MS)

    finally:
        # Ante parada/error, el rele se desactiva.
        buzzer.off()
        rele.value(RELE_OFF)
        servo.duty_u16(0)
        cerrar_cliente(cliente)


try:
    iniciar()
except KeyboardInterrupt:
    print("SafeDrop detenido")
finally:
    servo.deinit()
