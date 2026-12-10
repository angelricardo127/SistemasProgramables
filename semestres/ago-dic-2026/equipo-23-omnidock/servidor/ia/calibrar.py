# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  servidor/ia/calibrar.py
# Objetivo: Entrenar la red de billetes con fotos reales tomadas DENTRO de la
#           alcancía (con su LED y su fondo negro).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
#
# Todo se corre desde la carpeta servidor/, con Mosquitto y las dos placas
# prendidas y mqtt_bridge.py APAGADO (si no, devolvería los billetes).
#
# 0. Revisar que todo esté listo (cámara, luz y Mosquitto):
#       python ia/calibrar.py revisar
# 1. Vacío primero (sirve para descartar la llanta y la plataforma):
#       python ia/calibrar.py capturar nada vacio 4
# 2. Billetes. A cada billete físico ponle un nombre (A, B, C...):
#       python ia/calibrar.py capturar 50 A
#    Lo metes de las 4 formas posibles; en cada una toma 3 fotos avanzándolo.
# 3. Lo que se debe rechazar (papel, recibo, billete de $1000):
#       python ia/calibrar.py capturar nada papel 20
# 4. python ia/calibrar.py entrenar     (compara 3 redes y guarda la mejor)
# 5. python ia/calibrar.py probar

import glob
import os
import sys
import threading
import time
import urllib.request

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ia.clasificador import ARCHIVO_MODELO, cargar_red, capturar_frame_rapido, obtener_flujo  # noqa: E402
from ia.sinteticas import generar as generar_sinteticas, hay_referencias  # noqa: E402
from ia.red_billetes import (BRILLO_MINIMO, CLASES, TIPOS, RedBilletes, calcular_zona,  # noqa: E402
                             examen, extraer, generar_desconocidos, hay_billete, hay_preentrenada)

IP_ESP32_CAM = os.environ.get("OMNIDOCK_IP_CAM", "192.168.200.207")  # la misma que en mqtt_bridge.py
CARPETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fotos_calibracion")
FORMAS = ["FRENTE, extremo 1", "FRENTE, extremo 2", "VUELTA, extremo 1", "VUELTA, extremo 2"]
FOTOS = 3  # fotos por cada vez que se mete (igual que MAX_FOTOS_BILLETE)
INTERVALO_HOLD_S = 20.0
_mqtt = None


def avisar_ip_cam():
    if "OMNIDOCK_IP_CAM" in os.environ:
        print(f"[CAM] Usando IP de la cámara: {IP_ESP32_CAM} (OMNIDOCK_IP_CAM)")
    else:
        print(f"[CAM] AVISO: OMNIDOCK_IP_CAM no está definida; usando IP por defecto: {IP_ESP32_CAM}")
        print('      En PowerShell: $env:OMNIDOCK_IP_CAM = "IP_DE_TU_CAMARA"')


def motor(comando):
    """Manda STEP, REJECT o HOLD a la ESP32; devuelve False si no hay broker."""
    global _mqtt
    if _mqtt is None:
        try:
            import paho.mqtt.client as mqtt
            try:
                c = mqtt.Client()
            except (TypeError, ValueError):
                c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
            if os.environ.get("OMNIDOCK_MQTT_USER"):
                c.username_pw_set(os.environ["OMNIDOCK_MQTT_USER"], os.environ.get("OMNIDOCK_MQTT_PASS"))
            c.connect("127.0.0.1", 1883, 60)
            c.loop_start()
            _mqtt = c
        except Exception as err:
            print("  (sin Mosquitto, mueve el billete a mano:", err, ")")
            _mqtt = False
    if _mqtt is False:
        return False
    _mqtt.publish("omnidock/actuador/motor/cmd", comando)
    return True


def luz(estado):
    """Prende (ON) o apaga (OFF) los LED blancos de la cámara (GPIO 23 de la ESP32 principal).
    Con billete se prenden solos; para las fotos de vacío hay que prenderlos a mano,
    porque la red debe ver todo con la MISMA luz."""
    if _mqtt is None:
        motor("HOLD")  # abre la conexión
    if _mqtt:
        _mqtt.publish("omnidock/actuador/luz/cmd", estado)
        if estado == "ON":
            time.sleep(1.5)  # la cámara tarda en ajustar su exposición a la luz nueva
        return True
    return False


def esperar_enter(mensaje):
    """Espera Enter y manda HOLD cada 20 s para que la ESP32 no expulse el billete."""
    motor("HOLD")
    detener = threading.Event()

    def mantener():
        while not detener.wait(INTERVALO_HOLD_S):
            motor("HOLD")

    hilo = threading.Thread(target=mantener, daemon=True)
    hilo.start()
    try:
        return input(mensaje)
    finally:
        detener.set()


def pedir_foto():
    obtener_flujo(IP_ESP32_CAM)
    for _ in range(3):
        motor("HOLD")
        foto = capturar_frame_rapido(IP_ESP32_CAM)
        if foto is not None:
            return foto
        print("  la cámara no contestó, se reintenta...")
        time.sleep(0.5)
    return None


def avanzar():
    if motor("STEP"):
        time.sleep(0.8)
    else:
        esperar_enter("  Avanza el billete 1 cm y presiona Enter...")


def guardar(clase, nombre, foto):
    destino = os.path.join(CARPETA, clase)
    os.makedirs(destino, exist_ok=True)
    cv2.imwrite(os.path.join(destino, f"{nombre}_{time.time_ns()}.png"), foto)
    if clase == "nada":
        print("  guardada")
        return
    brillo = foto.mean()
    nitidez = cv2.Laplacian(cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    aviso = ""
    if brillo < BRILLO_MINIMO * 2:
        aviso = "  <- MUY OSCURA: pon más luz"
    elif (foto.min(axis=2) > 245).mean() > 0.15:
        aviso = "  <- QUEMADA: hay reflejo, difumina los LED"
    print(f"  guardada, brillo {brillo:.0f}, nitidez {nitidez:.0f}{aviso}")


def capturar(clase, billete, cantidad):
    nombre = billete.replace("_", "-")
    if clase == "nada":
        luz("ON")  # el vacío y lo que no corta la barrera también se fotografían con luz
        for i in range(cantidad):
            esperar_enter(f"[{i + 1}/{cantidad}] Pon lo que sigue (o nada, si es vacío) y presiona Enter...")
            foto = pedir_foto()
            if foto is not None:
                guardar(clase, nombre, foto)
            if nombre.lower() != "vacio":
                motor("REJECT")
        luz("OFF")
        return
    for i in range(cantidad):
        esperar_enter(f"[{i + 1}/{cantidad}] Mete el billete de ${clase}: {FORMAS[i % 4]}. Cuando la llanta lo detenga, Enter...")
        k = intentos = 0
        while k < FOTOS and intentos < FOTOS + 3:
            if intentos:
                avanzar()
            intentos += 1
            foto = pedir_foto()
            if foto is None:
                continue
            if not hay_billete(foto, (0.13, 0.0, 1.0, 1.0)):
                print("  el billete todavía no llega a la cámara: se avanza")
                continue
            guardar(clase, nombre, foto)
            k += 1
        motor("REJECT")


def leer_fotos():
    fotos, etiquetas, grupos, vacias = [], [], [], []
    for c in CLASES:
        for f in sorted(glob.glob(os.path.join(CARPETA, c, "*.png"))):
            img = cv2.imread(f)
            if img is None:
                continue
            if img.shape[:2] != (120, 160):  # foto de respaldo del video (80x60)
                img = cv2.resize(img, (160, 120), interpolation=cv2.INTER_LINEAR)
            g =os.path.basename(f).split("_")[0]
            fotos.append(img)
            etiquetas.append(c)
            grupos.append(g)
            if c == "nada" and g.lower() == "vacio":
                vacias.append(img)
    return fotos, etiquetas, grupos, vacias


def entrenar():
    fotos, et, gr, vacias = leer_fotos()
    for c in CLASES:
        print(f"  {c:>4}: {et.count(c)} fotos, {len({g for g, e in zip(gr, et) if e == c})} distintos")
    faltan = [c for c in CLASES if et.count(c) < 6]
    if faltan:
        print("Faltan fotos (mínimo 6, mejor 36) de:", ", ".join(faltan))
        return
    zona = calcular_zona([f for f, e in zip(fotos, et) if e != "nada"], vacias)
    print("Zona útil de la foto: %d%% a %d%% de ancho, %d%% a %d%% de alto" % tuple(round(100 * q) for q in (zona[0], zona[2], zona[1], zona[3])))
    if not vacias:
        print("  (sin fotos 'vacio' se usa toda la imagen)")

    if hay_referencias():
        sint, et_s = generar_sinteticas(fotos, et, vacias)
        print(f"  + {len(sint)} fotos sintéticas hechas con las imágenes oficiales (ia/referencias/)")
    else:
        sint, et_s = [], []
        print("  (sin ia/referencias/: se entrena solo con tus fotos)")
    extra = generar_desconocidos([f for f, e in zip(fotos, et) if e != "nada"], max(60, len(fotos) // 3))
    fotos, et, gr = fotos + extra, et + ["nada"] * len(extra), gr + ["inventado"] * len(extra)

    def avance(i, n):
        if i % 10 == 0 or i == n:
            print(f"\r  Analizando fotos {i}/{n}", end="", flush=True)

    rasgos = extraer(fotos, zona, avance=avance)
    if sint:
        rasgos += extraer(sint, zona, copias=2, semilla=5, avance=avance)
        et, gr = et + et_s, gr + ["sint"] * len(sint)
    print()
    tipos = TIPOS if hay_preentrenada() else ["propia"]
    if len(tipos) == 1:
        print("No está ia/modelo/banknote_net.onnx: solo se usa la red propia.")
    mejor, mejor_puntos = tipos[-1], None
    distintos = {c: {g for g, e in zip(gr, et) if e == c} for c in CLASES if c != "nada"}
    if min(len(v) for v in distintos.values()) < 2:
        print("Se necesitan al menos 2 billetes distintos de cada valor para el examen. Se guarda sin examen: NO es confiable.")
    else:
        print(f"Examen con billetes que cada red nunca vio ({FOTOS} fotos por billete):")
        for t in tipos:
            bien, rech, mal = examen(rasgos, et, gr, t, zona, FOTOS)
            print(f"  {t:>13}: {bien}/{bien + rech + len(mal)} bien, {rech} rechazados, {len(mal)} EQUIVOCADOS")
            for g, c, leido, conf in mal:
                print(f"{'':>17}billete {g} de ${c} leído como ${leido} ({conf:.2f})")
            puntos = len(mal) * 20 + rech
            if mejor_puntos is None or puntos <= mejor_puntos:  # en empate gana la más completa
                mejor, mejor_puntos = t, puntos
        print("Mejor red:", mejor)
    RedBilletes.entrenar(rasgos, et, gr, mejor, zona).guardar(ARCHIVO_MODELO)
    print("Lista:", ARCHIVO_MODELO)


def revisar():
    """Revisa en segundos que la cámara, la luz y Mosquitto estén listos para tomar fotos."""
    listo = True
    print("1) Cámara:", IP_ESP32_CAM)
    luz("ON")
    foto = None
    for _ in range(2):
        foto = capturar_frame_rapido(IP_ESP32_CAM)
        if foto is not None:
            break
    if foto is None:
        listo = False
        print("   NO contesta. Revisa que la cámara esté prendida, en el mismo Wi-Fi que esta compu,")
        print("   y que la IP sea la que imprime en Thonny. Prueba abrir http://%s/ver" % IP_ESP32_CAM)
    else:
        h, w = foto.shape[:2]
        brillo = foto.mean()
        nitidez = cv2.Laplacian(cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        quemada = (foto.min(axis=2) > 245).mean()
        ruta = os.path.join(os.path.dirname(CARPETA), "vista_previa_calibracion.png")
        cv2.imwrite(ruta, foto)
        print(f"   contesta: foto de {w}x{h}, brillo {brillo:.0f}, nitidez {nitidez:.0f}. Guardada en {ruta}")
        if brillo < BRILLO_MINIMO * 2:
            listo = False
            print("   MUY OSCURA: prende los LED blancos. Deben estar prendidos SIEMPRE igual (también al entrenar).")
        elif quemada > 0.15:
            listo = False
            print("   QUEMADA: hay reflejo. Pon papel blanco o cinta mate sobre los LED.")
    luz("OFF")
    print("2) Mosquitto en esta compu:")
    if motor("HOLD"):
        print("   contesta: la llanta avanzará y devolverá los billetes sola.")
    else:
        listo = False
        print("   NO contesta: arráncalo (ver servidor/mosquitto/LEEME.md). Sin él tendrás que mover el billete a mano.")
    print("3) Fotos que ya tienes:")
    for c in CLASES:
        archivos = glob.glob(os.path.join(CARPETA, c, "*.png"))
        nombres = sorted({os.path.basename(f).split("_")[0] for f in archivos})
        print(f"   {c:>4}: {len(archivos):3d} fotos  {', '.join(nombres)}")
    print("Recuerda: mqtt_bridge.py debe estar APAGADO mientras tomas fotos.")
    print("LISTO para tomar fotos." if listo else "Corrige lo de arriba antes de tomar fotos.")


def probar():
    red = cargar_red()
    if red is None:
        print("Primero corre: python ia/calibrar.py entrenar")
        return
    print("Red:", red.tipo)
    while esperar_enter("Mete un billete y presiona Enter (s = salir): ").strip().lower() != "s":
        ev = []
        for k in range(FOTOS):
            if k:
                avanzar()
            foto = pedir_foto()
            if foto is None:
                break
            ev.append(red.evaluar(foto))
            clase, conf, motivo = red.decidir(ev)
            print(f"  foto {k + 1}: {'$' + clase if clase else 'RECHAZADO'}  confianza {conf:.2f}  ({motivo})")
        motor("REJECT")


if __name__ == "__main__":
    avisar_ip_cam()
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "capturar" and a[1] in CLASES:
        capturar(a[1], a[2], int(a[3]) if len(a) > 3 else 4)
    elif a[:1] == ["entrenar"]:
        entrenar()
    elif a[:1] == ["probar"]:
        probar()
    elif a[:1] == ["revisar"]:
        revisar()
    else:
        print("Uso:\n  python ia/calibrar.py capturar <20|50|100|200|500|nada> <nombre> [veces]"
              "\n  python ia/calibrar.py entrenar\n  python ia/calibrar.py probar")
    if _mqtt:
        time.sleep(0.5)  # deja salir el último mensaje
