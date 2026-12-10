# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  mqtt_bridge.py
# Objetivo: Puente entre broker Mosquitto, modelo OpenCV y Firebase,
#           respetando la estructura de colecciones exigida en el Sprint 3.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

import base64
import json
import os
import re
import subprocess
import time
import threading
from datetime import datetime
import urllib.request
import cv2
import numpy as np
import paho.mqtt.client as mqtt
import firebase_admin
from firebase_admin import credentials, db
from ia.clasificador import (
    cargar_red, clasificar_billete_ia, decodificar_imagen,
    capturar_frame_rapido, obtener_flujo
)

# ================= CONFIGURACIÓN =================
BROKER = "127.0.0.1"
PORT = 1883
# Usuario y contraseña del broker: se leen de variables de entorno para no
# escribirlos en el código (ver servidor/mosquitto/LEEME.md).
MQTT_USER = os.environ.get("OMNIDOCK_MQTT_USER")
MQTT_PASS = os.environ.get("OMNIDOCK_MQTT_PASS")
IP_ESP32_CAM = os.environ.get("OMNIDOCK_IP_CAM", "192.168.200.207")  # Definir con OMNIDOCK_IP_CAM según la red
FIREBASE_DB_URL = "https://omnidock-eq23-default-rtdb.firebaseio.com"

TOPIC_SUB = "omnidock/#"
TOPIC_CMD_MOTOR = "omnidock/actuador/motor/cmd"
TOPIC_CMD_AUDIO = "omnidock/actuador/audio/cmd"
TOPIC_ESTADO_SALDO = "omnidock/servidor/saldo"
TOPIC_RETIRO = "omnidock/servidor/retiro"  # el dashboard avisa qué se sacó de la bóveda
TOPIC_INGRESO_MANUAL = "omnidock/servidor/ingreso_manual"  # lo que entró y no se detectó
TOPIC_HISTORICO = "omnidock/servidor/historico"  # [[ms, saldo], ...] para la gráfica
MAX_PUNTOS_HISTORICO = 5000  # cada punto es un cambio del saldo

# Pistas para decir un monto (ver firmware/audios/generar_audios.py)
PISTA_RETIRASTE, PISTA_PESOS, PISTA_PESO, PISTA_MIL, PISTA_CIEN, PISTA_CIENTO = 15, 16, 17, 18, 19, 20
PISTA_200 = 21          # 21 = doscientos ... 28 = novecientos
PISTA_NUMERO_1 = 101    # 101 = "un" ... 199 = "noventa y nueve"

PISTAS_BILLETES = {20: 13, 50: 9, 100: 10, 200: 11, 500: 12}
# Rutas fijas junto a este archivo: funciona igual si lo arrancas desde otra carpeta
CARPETA = os.path.dirname(os.path.abspath(__file__))
ARCHIVO_RESPALDO_LOCAL = os.path.join(CARPETA, "estado_boveda.json")
ARCHIVO_CREDENCIALES = os.path.join(CARPETA, "credenciales_firebase.json")
ARCHIVO_HISTORICO = os.path.join(CARPETA, "historico_saldo.json")

# Con /stream activo en segundo plano la foto se toma al instante (0.15 s)
# en cuanto la ESP32 principal publica billete_in.
ESPERA_FOTO_MQTT_S = 0.15
MAX_FOTOS_BILLETE = 3      # fotos por billete, avanzando entre una y otra
MAX_AVANCES_BILLETE = 6    # si el billete no llega a la cámara, se avanza hasta 6 veces
CONFIANZA_DIRECTA = 0.93   # con esto basta una sola foto
_billete_lock = threading.Lock()
_billete_pendiente = {"activo": False, "timer": None}
# El saldo se modifica desde el hilo de MQTT y desde el de la cámara: un solo candado
_estado_lock = threading.RLock()

estado_boveda = {
    "saldo_total": 0,
    "monedas": {"1": 0, "2": 0, "5": 0, "10": 0},
    "billetes": {"20": 0, "50": 0, "100": 0, "200": 0, "500": 0},
    "puerta_abierta": False,
    "firebase_sync": False,
    "historial": []
}

# Cada cambio del saldo con su hora; el dashboard lo agrupa por hora, día, semana o mes
serie_saldo = []

def guardar_json(ruta, datos):
    # se escribe a un archivo temporal y luego se reemplaza: si se va la luz a media
    # escritura no se pierde lo guardado
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)

def cargar_estado_previo():
    global estado_boveda
    if os.path.exists(ARCHIVO_RESPALDO_LOCAL):
        try:
            with open(ARCHIVO_RESPALDO_LOCAL, "r", encoding="utf-8") as f:
                estado_boveda.update(json.load(f))
            print(f"[RESPALDO] Saldo recuperado: ${estado_boveda['saldo_total']} MXN")
        except Exception:
            pass
    if os.path.exists(ARCHIVO_HISTORICO):
        try:
            with open(ARCHIVO_HISTORICO, "r", encoding="utf-8") as f:
                serie_saldo.extend(json.load(f))
            print(f"[RESPALDO] Historial de la gráfica: {len(serie_saldo)} puntos")
        except Exception:
            pass

# ================= INTEGRACIÓN FIREBASE =================
try:
    if os.environ.get("OMNIDOCK_SIN_FIREBASE") == "1":
        raise RuntimeError("desactivado con OMNIDOCK_SIN_FIREBASE=1 (modo prueba, el saldo queda en estado_boveda.json)")
    print("[SERVIDOR] Inicializando Firebase Admin SDK...")
    # Inicializa con el archivo descargado
    cred = credentials.Certificate(ARCHIVO_CREDENCIALES)
    firebase_admin.initialize_app(cred, {
        'databaseURL': FIREBASE_DB_URL
    })
    FIREBASE_ACTIVO = True
    print("[SERVIDOR] Firebase inicializado correctamente.")
except Exception as e:
    print(f"[ERROR] No se pudo inicializar Firebase: {e}")
    FIREBASE_ACTIVO = False


def sincronizar_firebase(evento=None, datos_evento=None, tipo="lectura"):
    """
    Guarda estado local y sube los datos a Firebase estructurados por:
    /lecturas/{timestamp}, /eventos_ia/{timestamp} y /estado_actual/
    """
    try:
        guardar_json(ARCHIVO_RESPALDO_LOCAL, estado_boveda)
    except Exception as e:
        print(f"[RESPALDO] No se pudo guardar el saldo local: {e}")

    if not FIREBASE_ACTIVO:
        estado_boveda["firebase_sync"] = False
        return

    ts = str(int(time.time() * 1000))
    exito_sync = True

    try:
        # 1. Actualizar nodo principal: /estado_actual/
        ref_estado = db.reference('omnidock/estado_actual')
        ref_estado.set(estado_boveda)

        # 2. Registrar evento histórico en su colección respectiva
        if evento and datos_evento:
            if tipo == "lectura":
                ref_evento = db.reference(f'omnidock/lecturas/{ts}')
                ref_evento.set(datos_evento)
            elif tipo == "evento_ia":
                ref_evento = db.reference(f'omnidock/eventos_ia/{ts}')
                ref_evento.set(datos_evento)
            elif tipo == "retiro":
                db.reference(f'omnidock/retiros/{ts}').set(datos_evento)
    except Exception as e:
        print(f"[ERROR FIREBASE] Falla al sincronizar: {e}")
        exito_sync = False

    estado_boveda["firebase_sync"] = exito_sync

# ================= LÓGICA PRINCIPAL =================
def capturar_frame_http():
    return capturar_frame_rapido(IP_ESP32_CAM)

# ---------- La cámara cambia de IP cuando la zona móvil le da otra ----------
def es_camara(ip, timeout=2.5):
    """Solo lee los encabezados de /capture: la cámara manda X-Formato aunque el Wi-Fi esté lento."""
    try:
        r = urllib.request.urlopen(f"http://{ip}/capture", timeout=timeout)
        ok = r.headers.get("X-Formato") is not None
        r.close()
        return ok
    except Exception:
        return False

def equipos_zona_movil():
    """IPs 192.168.137.x que Windows tiene anotadas (los equipos conectados a la zona móvil)."""
    try:
        salida = subprocess.run(["arp", "-a"], capture_output=True, timeout=5).stdout.decode("latin-1")
    except Exception:
        return []
    ips = re.findall(r"(192\.168\.137\.\d+)\s+([0-9a-fA-F-]{17})", salida)
    return [ip for ip, mac in ips if not ip.endswith((".1", ".255")) and mac.lower() != "ff-ff-ff-ff-ff-ff"]

def buscar_camara():
    for ip in [IP_ESP32_CAM] + [i for i in equipos_zona_movil() if i != IP_ESP32_CAM]:
        if es_camara(ip):
            return ip
    return None

def vigilar_camara():
    """Si el video deja de llegar, busca la cámara otra vez (por si cambió de IP)."""
    global IP_ESP32_CAM
    while True:
        time.sleep(10)
        if obtener_flujo(IP_ESP32_CAM).segundos_sin_video() < 15:
            continue
        ip = buscar_camara()
        if ip and ip != IP_ESP32_CAM:
            print(f"[CAM] La cámara ahora está en {ip} (antes {IP_ESP32_CAM}).")
            IP_ESP32_CAM = ip
            obtener_flujo(ip)
        elif not ip:
            print(f"[CAM] No encuentro la cámara (última IP {IP_ESP32_CAM}). Revisa su alimentación y el Wi-Fi.")

def iniciar_espera_billete(client):
    """Marca que hay un billete esperando foto y arranca el respaldo HTTP."""
    with _billete_lock:
        if _billete_pendiente["activo"]:
            return  # ya hay un billete en proceso; se ignora el aviso repetido
        _billete_pendiente["activo"] = True
        timer = threading.Timer(ESPERA_FOTO_MQTT_S, respaldo_foto_http, args=(client,))
        timer.daemon = True
        _billete_pendiente["timer"] = timer
        timer.start()

def tomar_billete_pendiente():
    """Devuelve True solo la primera vez por billete (MQTT o respaldo HTTP)."""
    with _billete_lock:
        if not _billete_pendiente["activo"]:
            return False
        _billete_pendiente["activo"] = False
        if _billete_pendiente["timer"]:
            _billete_pendiente["timer"].cancel()
            _billete_pendiente["timer"] = None
        return True

def clasificar_y_responder(client, frame):
    if frame is None:
        # sin foto no se puede validar: se devuelve el billete al usuario
        registrar_evento("Cámara sin conexión — billete devuelto", 0, "alerta")
        client.publish(TOPIC_CMD_MOTOR, "REJECT")
        publicar_saldo(client)
        return
    fotos = []
    denominacion, confianza = clasificar_billete_ia(frame, fotos)
    # si duda, el billete avanza un poco, se toma otra foto y se combinan
    def utiles():
        return sum(1 for e in fotos if e[0] is not None)  # fotos en las que sí se ve el billete

    while (utiles() < MAX_FOTOS_BILLETE and len(fotos) < MAX_AVANCES_BILLETE and cargar_red() is not None
           and (denominacion is None or confianza < CONFIANZA_DIRECTA)):
        client.publish(TOPIC_CMD_MOTOR, "STEP")
        time.sleep(0.8)
        otra = capturar_frame_http()
        if otra is None:
            break
        denominacion, confianza = clasificar_billete_ia(otra, fotos)
    procesar_resultado_billete(client, denominacion, confianza)

def respaldo_foto_http(client):
    if tomar_billete_pendiente():
        print("[BILLETE] La cámara no mandó foto por MQTT; se pide por HTTP.")
        clasificar_y_responder(client, capturar_frame_http())

def registrar_evento(descripcion, monto=0, categoria="info"):
    hora = datetime.now().strftime("%H:%M:%S")
    estado_boveda["historial"].insert(0, {
        "hora": hora,
        "evento": descripcion,
        "monto": monto,
        "categoria": categoria
    })
    estado_boveda["historial"] = estado_boveda["historial"][:20]

def publicar_saldo(client):
    client.publish(TOPIC_ESTADO_SALDO, json.dumps(estado_boveda), retain=True)
    anotar_saldo(client)

def publicar_historico(client):
    client.publish(TOPIC_HISTORICO, json.dumps(serie_saldo, separators=(",", ":")), retain=True)

def anotar_saldo(client):
    """Agrega un punto a la gráfica si el saldo cambió desde el último."""
    with _estado_lock:  # también se llama desde el hilo de la cámara
        _anotar_saldo(client)

def _anotar_saldo(client):
    saldo = estado_boveda["saldo_total"]
    if serie_saldo and serie_saldo[-1][1] == saldo:
        return
    ts = int(time.time() * 1000)
    serie_saldo.append([ts, saldo])
    del serie_saldo[:-MAX_PUNTOS_HISTORICO]
    try:
        guardar_json(ARCHIVO_HISTORICO, serie_saldo)
    except Exception as e:
        print(f"[RESPALDO] No se pudo guardar el historial: {e}")
    if FIREBASE_ACTIVO:
        try:
            db.reference(f"omnidock/historico_saldo/{ts}").set(saldo)
        except Exception as e:
            print(f"[ERROR FIREBASE] Historial: {e}")
    publicar_historico(client)

CARPETA_MP3 = os.path.join(CARPETA, "..", "firmware", "audios", "mp3")
_BITRATES = {1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
             2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]}
_MUESTREO = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}
_duraciones = {}

def duracion_mp3_ms(pista):
    """Duración de /mp3/000N.mp3 sumando sus cuadros MPEG (los de gTTS no traen el dato).
    El DFPlayer de la alcancía no avisa cuando termina, así que la ESP32 usa este tiempo."""
    if pista in _duraciones:
        return _duraciones[pista]
    ms = 1200  # si el archivo no está en la laptop
    try:
        with open(os.path.join(CARPETA_MP3, f"{pista:04d}.mp3"), "rb") as f:
            datos = f.read()
        i = 10 + int.from_bytes(bytes(b & 0x7F for b in datos[6:10]), "big") if datos[:3] == b"ID3" else 0
        segundos = 0.0
        while i + 4 <= len(datos):
            h = int.from_bytes(datos[i:i + 4], "big")
            version, capa = (h >> 19) & 3, (h >> 17) & 3
            ib, im = (h >> 12) & 15, (h >> 10) & 3
            if (h >> 21) != 0x7FF or version == 1 or capa != 1 or ib in (0, 15) or im == 3:
                i += 1
                continue
            muestreo = _MUESTREO[version][im]
            kbps = _BITRATES[1 if version == 3 else 2][ib]
            muestras = 1152 if version == 3 else 576
            i += muestras // 8 * kbps * 1000 // muestreo + ((h >> 9) & 1)
            segundos += muestras / muestreo
        if segundos:
            ms = int(segundos * 1000)
    except OSError:
        pass
    _duraciones[pista] = ms
    return ms

def _pistas_menor_mil(n):
    centenas, resto = divmod(n, 100)
    pistas = []
    if centenas == 1:
        pistas.append(PISTA_CIEN if resto == 0 else PISTA_CIENTO)
    elif centenas > 1:
        pistas.append(PISTA_200 + centenas - 2)
    if resto:
        pistas.append(PISTA_NUMERO_1 + resto - 1)
    return pistas

def pistas_monto(monto):
    """'Retiraste' + monto en palabras + 'pesos', como lista de pistas del DFPlayer."""
    miles, resto = divmod(monto, 1000)
    pistas = [PISTA_RETIRASTE]
    if miles:
        if miles > 1:
            pistas += _pistas_menor_mil(miles)
        pistas.append(PISTA_MIL)
    pistas += _pistas_menor_mil(resto)
    pistas.append(PISTA_PESO if monto == 1 else PISTA_PESOS)
    return pistas

def leer_piezas(datos):
    """{"monedas": {"10": 3}, "billetes": {...}} -> piezas válidas por grupo, o lanza ValueError."""
    piezas = {"monedas": {}, "billetes": {}}
    for grupo in piezas:
        for denom, n in (datos.get(grupo) or {}).items():
            if denom not in estado_boveda[grupo]:
                raise ValueError(f"denominación desconocida: {grupo} ${denom}")
            n = int(n)
            if n < 0:
                raise ValueError("cantidad negativa")
            if n:
                piezas[grupo][denom] = n
    return piezas

def procesar_ingreso_manual(client, datos, ts_iso):
    """Suma lo que la alcancía se tragó sin reconocer (el dueño lo anota en el dashboard)."""
    piezas = leer_piezas(datos)
    monto = sum(int(d) * n for g in piezas.values() for d, n in g.items())
    if monto == 0:
        return
    for grupo, p in piezas.items():
        for denom, n in p.items():
            estado_boveda[grupo][denom] += n
    estado_boveda["saldo_total"] += monto
    detalle = ", ".join(f"{n} de ${d}" for g in piezas.values() for d, n in g.items())
    registrar_evento(f"Ingreso manual ({detalle})", monto, "manual")
    sincronizar_firebase("Ingreso Manual", {"sensor": "manual", "valor": monto, "monedas": piezas["monedas"],
                                            "billetes": piezas["billetes"], "timestamp": ts_iso}, "lectura")
    print(f"[MANUAL] +${monto} MXN ({detalle}). Saldo: ${estado_boveda['saldo_total']} MXN")
    publicar_saldo(client)

def piezas_para_monto(monto):
    """Combinación de lo que hay en la bóveda que suma exactamente `monto` con las menos
    piezas posibles (así salen primero los billetes). None si no se puede armar."""
    tipos = [(g, d) for g in ("monedas", "billetes") for d in estado_boveda[g]]
    # cada denominación se parte en paquetes 1, 2, 4, ... piezas: mochila 0/1 rápida
    paquetes = []
    for idx, (g, d) in enumerate(tipos):
        hay, k = estado_boveda[g][d], 1
        while hay > 0:
            k = min(k, hay)
            paquetes.append((idx, k, k * int(d)))
            hay -= k
            k *= 2
    INF = float("inf")
    piezas = [0] + [INF] * monto
    combo = [(0,) * len(tipos)] + [None] * monto
    for idx, k, valor in paquetes:
        for a in range(monto, valor - 1, -1):
            if piezas[a - valor] + k < piezas[a]:
                piezas[a] = piezas[a - valor] + k
                c = list(combo[a - valor])
                c[idx] += k
                combo[a] = tuple(c)
    if combo[monto] is None:
        return None
    quitar = {"monedas": {}, "billetes": {}}
    for (g, d), n in zip(tipos, combo[monto]):
        if n:
            quitar[g][d] = n
    return quitar

def procesar_retiro(client, datos, ts_iso):
    """Resta la cantidad que el dueño escribió en el dashboard: {"monto": 530}."""
    monto = int(datos.get("monto", 0))
    if monto <= 0:
        return
    if monto > estado_boveda["saldo_total"]:
        # el dashboard ya lo valida; esto cubre dos pestañas abiertas a la vez
        registrar_evento(f"Retiro rechazado: ${monto} es más que el saldo", 0, "alerta")
        publicar_saldo(client)
        return
    quitar = piezas_para_monto(monto)
    if quitar:
        for grupo, piezas in quitar.items():
            for denom, n in piezas.items():
                estado_boveda[grupo][denom] -= n
        detalle = ", ".join(f"{n} de ${d}" for g in quitar.values() for d, n in g.items())
    else:
        # con lo que dice el desglose no se arma esa cantidad (p. ej. se tragó algo sin contarlo):
        # se respeta lo que el dueño dice que sacó y el desglose se queda igual
        quitar = {"monedas": {}, "billetes": {}}
        detalle = "desglose sin cambios"
    estado_boveda["saldo_total"] -= monto
    registrar_evento(f"Retiro de dinero ({detalle})", -monto, "retiro")
    sincronizar_firebase("Retiro", {"monto": monto, "monedas": quitar["monedas"],
                                    "billetes": quitar["billetes"], "timestamp": ts_iso}, "retiro")
    print(f"[RETIRO] -${monto} MXN ({detalle}). Saldo: ${estado_boveda['saldo_total']} MXN")
    pistas = pistas_monto(monto)
    client.publish(TOPIC_CMD_AUDIO, json.dumps({"pistas": pistas, "ms": [duracion_mp3_ms(p) for p in pistas]}))
    publicar_saldo(client)

def procesar_resultado_billete(client, denominacion, confianza):
    with _estado_lock:
        _procesar_resultado_billete(client, denominacion, confianza)

def _procesar_resultado_billete(client, denominacion, confianza):
    ts_iso = datetime.now().isoformat()
    if denominacion in [20, 50, 100, 200, 500]:
        estado_boveda["billetes"][str(denominacion)] += 1
        estado_boveda["saldo_total"] += denominacion
        registrar_evento(f"Billete validado por IA (${denominacion} MXN)", denominacion, "billete")
        
        datos_ia = {
            "deteccion": f"billete_{denominacion}_mxn",
            "accion": "PULL_MOTOR_Y_AUDIO",
            "confianza": confianza,
            "timestamp": ts_iso
        }
        sincronizar_firebase("Validacion IA", datos_ia, "evento_ia")

        client.publish(TOPIC_CMD_MOTOR, "PULL")
        pista = PISTAS_BILLETES.get(denominacion, 5)
        client.publish(TOPIC_CMD_AUDIO, json.dumps({"pista": pista}))
    else:
        registrar_evento("Billete no reconocido — Expulsado", 0, "alerta")
        datos_ia = {
            "deteccion": "rechazado",
            "accion": "REJECT_MOTOR",
            "confianza": confianza,
            "timestamp": ts_iso
        }
        sincronizar_firebase("Rechazo IA", datos_ia, "evento_ia")
        client.publish(TOPIC_CMD_MOTOR, "REJECT")
        
    publicar_saldo(client)

# ================= MQTT CALLBACKS =================
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[SERVIDOR] Conectado a Mosquitto ({BROKER}:{PORT}).")
        client.subscribe(TOPIC_SUB)
        with _estado_lock:
            sincronizar_firebase()
            publicar_saldo(client)
            publicar_historico(client)
    else:
        print(f"[SERVIDOR] Mosquitto rechazó la conexión (código {rc}). Revisa usuario y contraseña.")

def on_disconnect(client, userdata, rc):
    if rc != 0:
        print("[SERVIDOR] Se perdió la conexión con Mosquitto; se reintenta sola...")

def on_message(client, userdata, msg):
    # un mensaje mal formado no debe tumbar el servidor
    try:
        with _estado_lock:
            _on_message(client, userdata, msg)
    except Exception as e:
        print(f"[SERVIDOR] Mensaje ignorado en {msg.topic}: {e!r}")

def _on_message(client, userdata, msg):
    topico = msg.topic
    texto = msg.payload.decode("utf-8", errors="ignore")
    ts_iso = datetime.now().isoformat()

    if topico == "omnidock/sensor/moneda":
        datos = json.loads(texto)
        valor = int(datos.get("valor", 0))
        if str(valor) in estado_boveda["monedas"]:
            estado_boveda["monedas"][str(valor)] += 1
            estado_boveda["saldo_total"] += valor
            registrar_evento(f"Moneda ingresada (${valor} MXN)", valor, "moneda")
            sincronizar_firebase("Ingreso Moneda", {"sensor": "rampa_monedas", "valor": valor, "timestamp": ts_iso}, "lectura")
            publicar_saldo(client)

    elif topico == TOPIC_RETIRO:
        procesar_retiro(client, json.loads(texto), ts_iso)

    elif topico == TOPIC_INGRESO_MANUAL:
        procesar_ingreso_manual(client, json.loads(texto), ts_iso)

    elif topico == "omnidock/sensor/billete_in":
        # solo se espera la foto; se clasifica cuando llegue (una vez por billete)
        iniciar_espera_billete(client)

    elif topico == "omnidock/cam/frame":
        if not tomar_billete_pendiente():
            print("[BILLETE] Foto sin billete pendiente: se ignora (ya se procesó).")
            return
        datos = json.loads(texto)
        frame = None
        img_b64 = datos.get("imagen", "")
        if img_b64:
            frame = decodificar_imagen(base64.b64decode(img_b64), datos.get("formato"),
                                       datos.get("ancho"), datos.get("alto"))
        # en otro hilo: tomar más fotos tarda y no debe frenar los demás mensajes
        threading.Thread(target=clasificar_y_responder, args=(client, frame), daemon=True).start()

    elif topico == "omnidock/sensor/huella":
        datos = json.loads(texto)
        if datos.get("evento") == "registro":
            exito = datos.get("exito", False)
            id_h = datos.get("id", 1)
            msg_ev = f"Huella ID #{id_h} registrada" if exito else "Fallo al registrar"
            registrar_evento(msg_ev, 0, "biometria")
        else:
            if datos.get("acceso"):
                registrar_evento(f"Acceso biométrico (ID #{datos.get('id')})", 0, "biometria")
                estado_boveda["puerta_abierta"] = True
                sincronizar_firebase("Acceso Huella", {"sensor": "as608", "estado": "acceso_concedido", "id": datos.get('id')}, "lectura")
            else:
                registrar_evento("Huella rechazada", 0, "alerta")
                sincronizar_firebase("Rechazo Huella", {"sensor": "as608", "estado": "acceso_denegado"}, "lectura")
        publicar_saldo(client)

    elif topico == "omnidock/sensor/puerta":
        datos = json.loads(texto)
        abierta = bool(datos.get("abierta", False))
        estado_boveda["puerta_abierta"] = abierta
        if datos.get("alerta"):
            registrar_evento("¡ALERTA! Puerta forzada", 0, "alerta")
        
        sincronizar_firebase("Estado Puerta", {"sensor": "mc38", "abierta": abierta}, "lectura")
        publicar_saldo(client)

if __name__ == "__main__":
    if "OMNIDOCK_IP_CAM" in os.environ:
        print(f"[CAM] Usando IP de la cámara: {IP_ESP32_CAM} (OMNIDOCK_IP_CAM)")
    else:
        print(f"[CAM] AVISO: OMNIDOCK_IP_CAM no está definida; usando IP por defecto: {IP_ESP32_CAM}")
        print('      En PowerShell: $env:OMNIDOCK_IP_CAM = "IP_DE_TU_CAMARA"')
    obtener_flujo(IP_ESP32_CAM)
    threading.Thread(target=vigilar_camara, daemon=True).start()
    cargar_estado_previo()
    # paho-mqtt 2.x pide la versión de callbacks; con 1.6 no existe
    try:
        cliente_mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id="OmniDock_Backend_Server")
    except AttributeError:
        cliente_mqtt = mqtt.Client(client_id="OmniDock_Backend_Server")
    cliente_mqtt.on_connect = on_connect
    cliente_mqtt.on_disconnect = on_disconnect
    cliente_mqtt.on_message = on_message
    cliente_mqtt.reconnect_delay_set(min_delay=1, max_delay=10)
    if MQTT_USER:
        cliente_mqtt.username_pw_set(MQTT_USER, MQTT_PASS)
    while True:  # si Mosquitto todavía no arranca, se espera en vez de cerrarse
        try:
            cliente_mqtt.connect(BROKER, PORT, 60)
            break
        except OSError as e:
            print(f"[SERVIDOR] No se alcanza Mosquitto en {BROKER}:{PORT} ({e}). Reintento en 3 s...")
            time.sleep(3)
    cliente_mqtt.loop_forever(retry_first_connection=True)