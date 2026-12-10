# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  clasificador.py
# Objetivo: Lector de flujo continuo (/stream) de la ESP32-S3 CAM,
#           decodificador RGB565 con expansión de bits y clasificación con IA.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

import http.client
import os
import threading
import time
import urllib.request

import cv2
import numpy as np

from ia.red_billetes import RedBilletes

ARCHIVO_MODELO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelo_billetes.npz")
ARCHIVO_ULTIMA_FOTO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ultima_captura_billete.jpg")

_red = None
_red_mtime = None
_flujo_global = None
_flujo_lock = threading.Lock()

TAMANOS_RGB565 = {
    80 * 60 * 2: (80, 60),
    160 * 120 * 2: (160, 120),
    320 * 240 * 2: (320, 240),
    400 * 296 * 2: (400, 296),
    480 * 320 * 2: (480, 320),
    640 * 480 * 2: (640, 480),
}


def decodificar_imagen(datos, formato=None, ancho=None, alto=None):
    """Convierte los bytes de la ESP32-S3 CAM en una imagen BGR de OpenCV.
    Usa expansión de 5/6 a 8 bits con replicación para colores vivos y fieles.
    """
    if not datos:
        return None
    if formato in (None, "jpeg"):
        frame = cv2.imdecode(np.frombuffer(datos, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is not None or formato == "jpeg":
            return frame
    if not (ancho and alto) or int(ancho) * int(alto) * 2 != len(datos):
        if len(datos) not in TAMANOS_RGB565:
            return None
        ancho, alto = TAMANOS_RGB565[len(datos)]
    pixeles = np.frombuffer(datos, dtype=">u2").reshape((int(alto), int(ancho)))
    r5 = (pixeles >> 11) & 0x1F
    g6 = (pixeles >> 5) & 0x3F
    b5 = pixeles & 0x1F
    r = ((r5 << 3) | (r5 >> 2)).astype(np.uint8)
    g = ((g6 << 2) | (g6 >> 4)).astype(np.uint8)
    b = ((b5 << 3) | (b5 >> 2)).astype(np.uint8)
    return np.dstack((b, g, r))


def _leer_exacto(respuesta, cantidad):
    partes = []
    restante = cantidad
    while restante > 0:
        trozo = respuesta.read(restante)
        if not trozo:
            return None
        partes.append(trozo)
        restante -= len(trozo)
    return partes[0] if len(partes) == 1 else b"".join(partes)


class FlujoCamara:
    """Hilo en segundo plano que mantiene siempre el último fotograma de /stream
    listo en memoria (0 ms de espera al clasificar o capturar)."""

    def __init__(self, ip, puerto=80):
        self.ip = ip
        self.puerto = puerto
        self.activo = True
        self.fps = 0.0
        self._frame = None
        self._ts = 0.0
        self._version = 0
        self._lock = threading.Lock()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def obtener_reciente(self, max_edad_s=1.5, espera_s=1.2):
        """Devuelve el fotograma más nuevo del stream (esperando si aún no llega)."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < espera_s:
            with self._lock:
                if self._frame is not None and (time.monotonic() - self._ts) <= max_edad_s:
                    return self._frame.copy()
            time.sleep(0.03)
        return None

    def obtener_nuevo(self, version_anterior, espera_s=1.0):
        """Espera a que llegue un fotograma posterior a version_anterior."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < espera_s:
            with self._lock:
                if self._frame is not None and self._version > version_anterior:
                    return self._version, self._frame.copy()
            time.sleep(0.02)
        with self._lock:
            return self._version, (self._frame.copy() if self._frame is not None else None)

    def segundos_sin_video(self):
        """Cuánto lleva sin llegar un cuadro del stream (infinito si nunca llegó)."""
        with self._lock:
            return float("inf") if self._frame is None else time.monotonic() - self._ts

    def version_actual(self):
        with self._lock:
            return self._version

    def _publicar(self, imagen):
        with self._lock:
            self._frame = imagen
            self._ts = time.monotonic()
            self._version += 1

    def _bucle(self):
        while self.activo:
            try:
                conn = http.client.HTTPConnection(self.ip, self.puerto, timeout=5)
                conn.request("GET", "/stream", headers={"Cache-Control": "no-store"})
                resp = conn.getresponse()
                if resp.status != 200:
                    conn.close()
                    time.sleep(1.0)
                    continue
                ancho = int(resp.getheader("X-Ancho") or 160)
                alto = int(resp.getheader("X-Alto") or 120)
                formato = (resp.getheader("X-Formato") or "rgb565").lower()
                while self.activo:
                    cab = _leer_exacto(resp, 4)
                    if cab is None:
                        break
                    largo = int.from_bytes(cab, "little")
                    if largo <= 0 or largo > 4 * 1024 * 1024:
                        break
                    datos = _leer_exacto(resp, largo)
                    if datos is None:
                        break
                    img = decodificar_imagen(datos, formato, ancho, alto)
                    if img is not None:
                        self._publicar(img)
                conn.close()
            except Exception:
                time.sleep(0.6)


def obtener_flujo(ip):
    global _flujo_global
    with _flujo_lock:
        if _flujo_global is None or _flujo_global.ip != ip:
            if _flujo_global is not None:
                _flujo_global.activo = False
            _flujo_global = FlujoCamara(ip)
        return _flujo_global


def _foto_completa(ip, timeout=3):
    """Foto de 160x120 de /capture (4 veces más detalle que el video de 80x60)."""
    try:
        req = urllib.request.urlopen(f"http://{ip}/capture", timeout=timeout)
        return decodificar_imagen(req.read(), req.headers.get("X-Formato"),
                                  req.headers.get("X-Ancho"), req.headers.get("X-Alto"))
    except Exception:
        return None


def capturar_frame_rapido(ip):
    """Foto para la IA: primero la completa de /capture (el billete ya está detenido);
    si no contesta, el último cuadro del video. Entrenar y reconocer usan el mismo
    camino, así la red ve siempre el mismo tipo de imagen."""
    frame = _foto_completa(ip)
    if frame is not None:
        return frame
    flujo = obtener_flujo(ip)
    antes = flujo.version_actual()
    version, frame = flujo.obtener_nuevo(antes, espera_s=0.8)
    if frame is not None and version > antes:
        print("[CAMARA] /capture no contestó; se usa el video de 80x60.")
        return frame
    # NUNCA se usa un cuadro viejo: sería una foto de antes de meter el billete
    print("[CAMARA] La cámara no contesta (ni /capture ni el video). Revisa su alimentación y el Wi-Fi.")
    return None


def cargar_red():
    """Lee el modelo; se recarga solo cuando calibrar.py lo vuelve a entrenar."""
    global _red, _red_mtime
    if not os.path.exists(ARCHIVO_MODELO):
        return None
    mtime = os.path.getmtime(ARCHIVO_MODELO)
    if _red is None or mtime != _red_mtime:
        _red, _red_mtime = RedBilletes.cargar(ARCHIVO_MODELO), mtime
    return _red


def clasificar_billete_ia(frame, anteriores=None):
    """Devuelve (denominación, confianza 0-1) o (None, confianza) si no se reconoce."""
    if frame is None:
        return None, 0.0
    cv2.imwrite(ARCHIVO_ULTIMA_FOTO, frame)  # para revisar qué vio la cámara
    red = cargar_red()
    if red is None:
        print("[IA] Falta entrenar: corre ia/calibrar.py. El billete se devuelve.")
        return None, 0.0
    evaluaciones = anteriores if anteriores is not None else []
    evaluaciones.append(red.evaluar(frame))
    clase, confianza, motivo = red.decidir(evaluaciones)
    print(f"[IA] {'$' + clase if clase else 'RECHAZADO'} (confianza {confianza:.2f}; {motivo})")
    return (int(clase) if clase else None), round(confianza, 2)
