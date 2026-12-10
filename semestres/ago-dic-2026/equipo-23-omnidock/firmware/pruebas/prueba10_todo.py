# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba10_todo.py
# Objetivo: Prueba 10: revisa TODOS los componentes en orden y al final da un resumen.
#           Ábrelo en Thonny y córrelo con F5; contesta lo que pregunte en la consola.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
import socket
import network
from machine import ADC, Pin

try:
    import config
except ImportError:
    config = None

# GPIO 13, 14 y 26 son del ADC2: no se leen con el Wi-Fi prendido (se prende hasta el final)
wlan = network.WLAN(network.STA_IF)
wlan.active(False)

resultados = []

def anotar(nombre, ok, detalle=""):
    resultados.append((nombre, ok, detalle))
    print("   ->", "OK" if ok else "FALLA", detalle)

def si(pregunta):
    return input("   " + pregunta + " (s/n): ").strip().lower().startswith("s")

def titulo(n, texto):
    print("\n========== %d) %s ==========" % (n, texto))

def adc_de(pin_num):
    a = ADC(Pin(pin_num, Pin.IN))
    a.atten(ADC.ATTN_11DB)
    return a

def volts(a, n=32):
    return sum(a.read() for _ in range(n)) * 3.3 / 4095 / n

def esperar_voltaje(a, condicion, segundos):
    """Lee hasta que se cumpla la condición; devuelve el último voltaje."""
    fin = time.ticks_add(time.ticks_ms(), segundos * 1000)
    v = volts(a)
    while time.ticks_diff(fin, time.ticks_ms()) > 0:
        v = volts(a, 8)
        if condicion(v):
            return v
        time.sleep_ms(20)
    return v

print("PRUEBA COMPLETA DE OMNIDOCK. Ten a la mano un billete y una huella ya registrada.")
print("Al final copia el RESUMEN y mándaselo a Claude.")

# ---------------------------------------------------------------- 1. monedas
titulo(1, "Barreras de monedas (GPIO 13, 14, 26, 34)")
BARRERAS = (("$1 antes de la ventana", 13), ("$1 -> $2", 14), ("$2 -> $5", 26), ("$5 -> $10", 34))
for nombre, n in BARRERAS:
    a = adc_de(n)
    libre = volts(a)
    print("  Barrera GPIO %d (%s): libre = %.2f V" % (n, nombre, libre))
    input("   Tapa esta barrera con el dedo o un papel y da Enter (tienes 5 s)...")
    tapada = esperar_voltaje(a, lambda v: v > 2.5, 5)
    ok = libre < 1.0 and tapada > 2.5
    detalle = "libre %.2f V, tapada %.2f V" % (libre, tapada)
    if ok and libre >= 0.3:
        detalle += " (funciona, pero libre debería ser < 0.3 V: revisa alineación o luz del cuarto)"
    anotar("Barrera GPIO %d" % n, ok, detalle)

# ---------------------------------------------------------------- 2. billete
titulo(2, "Ranura de billetes (GPIO 32)")
a = adc_de(32)
input("   Deja la ranura VACÍA y da Enter...")
reposo = volts(a, 64)
input("   Mete un billete hasta que tope con la llanta y da Enter...")
con = esperar_voltaje(a, lambda v: v > reposo + 0.5, 5)
dif = con - reposo
anotar("Ranura de billetes", dif >= 0.5,
       "reposo %.2f V, con billete %.2f V, diferencia %.2f V (se necesita 0.5 o más)" % (reposo, con, dif))
input("   Saca el billete y da Enter...")

# ---------------------------------------------------------------- 3. puerta
titulo(3, "Reed switch de la puerta (GPIO 15)")
reed = Pin(15, Pin.IN, Pin.PULL_UP)
print("   Ahora la puerta está:", "ABIERTA" if reed.value() else "cerrada")
input("   Cierra la puerta y da Enter...")
cerrada = reed.value() == 0
input("   Abre la puerta (aleja el imán) y da Enter...")
abierta = reed.value() == 1
anotar("Reed switch", cerrada and abierta,
       "cerrada=%s, abierta=%s" % ("bien" if cerrada else "NO la detecta", "bien" if abierta else "NO la detecta"))
input("   Vuelve a cerrar la puerta y da Enter...")

# ---------------------------------------------------------------- 4. LED blancos
titulo(4, "LED blancos de la cámara (GPIO 23)")
en_bajo = getattr(config, "LUZ_ENCENDIDA_EN_BAJO", False) if config else False
luz = Pin(23, Pin.OUT, value=1 if en_bajo else 0)
def luz_valor(v):
    luz.value((0 if v else 1) if en_bajo else (1 if v else 0))
print("   Van a parpadear 3 veces...")
for _ in range(3):
    luz_valor(1); time.sleep(1)
    luz_valor(0); time.sleep_ms(500)
anotar("LED blancos", si("¿Prendieron y apagaron los 3 LED?"))
if not resultados[-1][1]:
    print("   Revisa: 5 V -> 100 ohm -> positivos juntos; negativos juntos -> GPIO 23;"
          " y en config.py LUZ_ENCENDIDA_EN_BAJO = True.")

# ---------------------------------------------------------------- 5. motor
titulo(5, "Motor del billete (L298N: IN1 18, IN2 19, ENA 21)")
from hal.dispositivos import MotorTraccion
motor = MotorTraccion(pin_in1=18, pin_in2=19, pin_ena=21)
input("   Sin billete en la ranura. Da Enter: jala 1 s hacia ADENTRO...")
motor.arrastrar_billete(); time.sleep(1); motor.detener()
adentro = si("¿Giró hacia adentro?")
input("   Da Enter: expulsa 1 s hacia AFUERA...")
motor.expulsar_billete(); time.sleep(1); motor.detener()
afuera = si("¿Giró hacia afuera?")
anotar("Motor", adentro and afuera,
       "" if adentro and afuera else "si giró al revés, intercambia los cables del motor en OUT1/OUT2")
reinicio = si("¿La ESP32 se reinició o los LED parpadearon solos al mover el motor?")
anotar("Alimentación con motor", not reinicio,
       "" if not reinicio else "le falta corriente: mide VIN con el motor girando (debe ser >= 4.8 V)")

# ---------------------------------------------------------------- 6. servo
titulo(6, "Servo del seguro (GPIO 2)")
from hal.dispositivos import ServoSeguro
servo = ServoSeguro(pin_num=2)
time.sleep(1)
print("   ABRIR..."); servo.abrir(); time.sleep(2)
print("   CERRAR..."); servo.cerrar(); time.sleep(2)
anotar("Servo", si("¿Abrió y volvió a cerrar el seguro?"))

# ---------------------------------------------------------------- 7. audio
titulo(7, "DFPlayer y bocina (TX 27 con 1 kohm, RX 25)")
from hal.dispositivos import ReproductorDFPlayer
audio = ReproductorDFPlayer(uart_id=1, tx_pin=27, rx_pin=25)
time.sleep(1)
audio.definir_volumen(25); time.sleep_ms(200); audio.definir_volumen(25)
for pista in (1, 2, 3, 4):
    print("   pista %d (/mp3/%04d.mp3)" % (pista, pista))
    audio.reproducir_pista(pista)
    time.sleep(3)
anotar("Audio", si("¿Se escucharon los 4 audios?"))
if not resultados[-1][1]:
    print("   Revisa: VCC a 5 V, GND, 1 kohm de D27 al pin 2, bocina SOLO en pines 6 y 8,"
          " microSD FAT32 con la carpeta mp3.")

# ---------------------------------------------------------------- 8. huella
titulo(8, "Lector de huella AS608 (TX 5, RX 4)")
from hal.dispositivos import LectorHuellaAS608
lector = LectorHuellaAS608(uart_id=2, tx_pin=5, rx_pin=4)
if not lector.conectado():
    anotar("Huella", False, "el lector no responde: V a 3.3 V, GND, TX del lector -> D4, RX -> D5")
else:
    print("   Lector conectado. Pon un dedo REGISTRADO (tienes 15 s)...")
    r = None
    fin = time.ticks_add(time.ticks_ms(), 15000)
    while r is None and time.ticks_diff(fin, time.ticks_ms()) > 0:
        r = lector.verificar_dedo()
        time.sleep_ms(200)
    if r is None:
        anotar("Huella", False, "conectado, pero no se puso ningún dedo")
    elif r < 0:
        anotar("Huella", True, "conectado; ese dedo NO está registrado (regístralo con prueba8_huella.py)")
    else:
        anotar("Huella", True, "acceso con ID %d" % r)

# ---------------------------------------------------------------- 9. Wi-Fi y broker
titulo(9, "Wi-Fi y broker MQTT")
if config is None:
    anotar("Wi-Fi", False, "no hay config.py en la placa")
else:
    redes = getattr(config, "REDES", None) or [
        {"ssid": config.WIFI_SSID, "pass": config.WIFI_PASS, "broker": config.MQTT_BROKER}]
    wlan.active(True)
    conectada = None
    for red in redes:
        print("   Probando red", red["ssid"], "...")
        try:
            wlan.disconnect()
        except OSError:
            pass
        wlan.connect(red["ssid"], red["pass"])
        fin = time.ticks_add(time.ticks_ms(), 12000)
        while not wlan.isconnected() and time.ticks_diff(fin, time.ticks_ms()) > 0:
            time.sleep_ms(200)
        if wlan.isconnected():
            conectada = red
            break
    if not conectada:
        anotar("Wi-Fi", False, "no entró a ninguna red: ¿zona móvil encendida y en 2.4 GHz?")
    else:
        ip = wlan.ifconfig()[0]
        primera = conectada is redes[0]
        anotar("Wi-Fi", True, "red %s, IP %s%s" % (conectada["ssid"], ip,
               "" if primera else " (OJO: no es la primera red de config.py)"))
        s = socket.socket()
        s.settimeout(3)
        try:
            s.connect(socket.getaddrinfo(conectada["broker"], 1883)[0][-1])
            anotar("Broker MQTT", True, conectada["broker"] + ":1883")
        except OSError as e:
            anotar("Broker MQTT", False, "%s:1883 no contesta (%s): ¿Mosquitto corriendo en la laptop?"
                   % (conectada["broker"], e))
        finally:
            s.close()

# ---------------------------------------------------------------- resumen
print("\n================ RESUMEN ================")
fallas = 0
for nombre, ok, detalle in resultados:
    if not ok:
        fallas += 1
    print("%-24s %-6s %s" % (nombre, "OK" if ok else "FALLA", detalle))
print("=========================================")
print("TODO BIEN" if fallas == 0 else "%d prueba(s) con FALLA" % fallas)
print("La cámara se prueba desde la laptop: servidor/iniciar.ps1 -SoloBuscar")
