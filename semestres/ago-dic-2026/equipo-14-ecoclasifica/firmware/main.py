# ============================================
# Proyecto:  EcoClasifica
# Archivo:   main.py
# Objetivo:  DevKit (mecanismo): recibe código 0-3, gira la tapa, buzzer, regresa a 0 por sensor de línea y avisa 'listo'.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

import time
import config
from red import Red
from hal.servo_continuo import ServoContinuo
from hal.linea import SeguidorLinea
from hal.buzzer import Buzzer

T_CLASE = b"ecoclasifica/ia/clase"
T_SERVO = b"ecoclasifica/actuador/servo/cmd"   # manual: 0 = ir a cero (homing), 1-3 = ciclo
T_BUZZER = b"ecoclasifica/actuador/buzzer/cmd"
P_LINEA = "ecoclasifica/sensor/linea"
P_LISTO = "ecoclasifica/mecanismo/listo"

REPOSO, IDA, TIRAR, REGRESO = 0, 1, 2, 3

servo = ServoContinuo()
linea = SeguidorLinea()
buzzer = Buzzer()

estado = REPOSO
destino = 0
fase = "A"          # A: esperar borde (tapa->hueco)  B: esperar primero tapa (venía del hueco)
t_estado = 0
pendiente = None    # (codigo, manual)


def on_mensaje(topico, msg):
    global pendiente
    print("MQTT <-", topico, msg)
    if topico == T_BUZZER:
        if msg == b"1":
            buzzer.encender()
        else:
            buzzer.apagar()
        return
    if topico in (T_CLASE, T_SERVO):
        try:
            c = int(msg)
        except ValueError:
            c = 0
        if c < 0 or c > 3:
            c = 0
        pendiente = (c, topico == T_SERVO)


red = Red(on_mensaje, [T_CLASE, T_SERVO, T_BUZZER], config.ID_CLIENTE_MECANISMO)


def iniciar_regreso():
    global estado, fase, t_estado
    fase = "A" if linea.hay_tapa() else "B"
    servo.regreso()
    t_estado = time.ticks_ms()
    estado = REGRESO
    print("Regresando a 0, fase", fase)


def terminar_ciclo(ok):
    global estado
    servo.detener()
    buzzer.apagar()
    estado = REPOSO
    print("Posición 0", "OK" if ok else "(TIMEOUT: se asume 0)")
    red.publicar(P_LISTO, 1)


if red.conectar_wifi():
    print("WiFi OK, IP:", red.ip())
else:
    print("WiFi: no se pudo conectar (se reintentará en el loop)")

# Homing al encender
for _ in range(10):          # deja estabilizar la lectura
    linea.actualizar()
    time.sleep_ms(5)
iniciar_regreso()

t_pub = time.ticks_ms()
while True:
    red.actualizar()
    cambio = linea.actualizar()
    ahora = time.ticks_ms()
    dt = time.ticks_diff(ahora, t_estado)

    if estado == REPOSO:
        if pendiente is not None:
            c, manual = pendiente
            pendiente = None
            if manual and c == 0:
                iniciar_regreso()
            elif c == 0:
                print("Código 0: no se mueve")
                red.publicar(P_LISTO, 1)
            else:
                destino = c
                servo.ida()
                t_estado = ahora
                estado = IDA
                print("Ida al sector", c, "por", config.T_SECTOR_MS[c], "ms")

    elif estado == IDA:
        if dt >= config.T_SECTOR_MS[destino]:
            servo.detener()
            buzzer.encender()
            t_estado = ahora
            estado = TIRAR
            print("En sector", destino, "- buzzer ON, tira tu basura")

    elif estado == TIRAR:
        if dt >= config.VENTANA_TIRAR_MS:
            if config.BUZZER_OFF_AL_INICIAR_REGRESO:
                buzzer.apagar()
            iniciar_regreso()

    elif estado == REGRESO:
        llego = False
        if cambio:
            if fase == "B" and linea.hay_tapa():
                fase = "A"
            elif fase == "A" and not linea.hay_tapa():
                llego = True
        if llego:
            if config.AJUSTE_REGRESO_MS:
                time.sleep_ms(config.AJUSTE_REGRESO_MS)
            terminar_ciclo(True)
        elif dt >= config.REGRESO_TIMEOUT_MS:
            terminar_ciclo(False)

    if estado != REPOSO:
        pendiente = None  # comandos recibidos en pleno ciclo se ignoran

    if time.ticks_diff(ahora, t_pub) >= 1000:
        t_pub = ahora
        red.publicar(P_LINEA, linea.crudo())

    time.sleep_ms(5)
