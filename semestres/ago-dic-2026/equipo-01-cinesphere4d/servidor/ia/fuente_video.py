# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/fuente_video.py
# Objetivo:  Elegir sola de dónde leer el video de la ESP32-CAM: por USB si está conectada, si no por WiFi
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# - USB: busca el adaptador CH340 de la CAM (VID 1A86; el ESP32 principal es CP210x y no se confunde)
#   y lee las fotos JPEG que manda (VIDEO_USB = True en firmware/esp32cam/config.py).
# - Webcam: si la CAM no manda video por USB, usa la webcam de la PC (WEBCAM_ACTIVA), con el mismo tamaño
#   y calidad de foto que la CAM.
# - WiFi: si no hay USB ni webcam, o deja de llegar video, lee http://IP/stream de la CAM.
# Revisa cada pocos segundos: si conectas el USB a media función, se cambia solo a USB.
# Misma forma de uso que los otros lectores: .start(), .ultimo() -> (imagen, número) y .origen (texto).
#
import os
import threading
import time
import urllib.request

import cv2
import numpy as np

BAUDIOS_USB = 115200          # USB_BAUDRATE en firmware/esp32cam/config.py
SIN_VIDEO_S = 8               # sin cuadros en este tiempo = se cambia de fuente
ARCHIVO_IP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camara_ip.txt")

# Webcam de la PC (p. ej. Logitech C920) como respaldo si la ESP32-CAM no manda video.
# Sus cuadros se reducen y comprimen igual que en la CAM (firmware/esp32cam/config.py: WIDTH, HEIGHT,
# JPEG_QUALITY) para que la IA y la interfaz trabajen exactamente igual que con la ESP32-CAM.
WEBCAM_ACTIVA = True          # False = solo ESP32-CAM
WEBCAM_INDICE = None          # None = automático (prefiere la webcam USB externa); un número fuerza ese índice
WEBCAM_ANCHO, WEBCAM_ALTO = 240, 176
WEBCAM_CALIDAD = 35
WEBCAM_FPS = 10               # tope de cuadros por segundo (la CAM da ~3; más no mejora la IA y gasta CPU)
# Cámaras que NO se eligen en automático si hay otra (en una laptop la integrada suele ser el índice 0)
WEBCAM_EVITAR = ("integrated", "integrada", "ir camera", "infrared", "virtual", "obs ")


def nombres_webcams():
    """Nombres de las webcams en el mismo orden de índices que usa cv2.CAP_DSHOW (lista vacía si falla).

    Se piden a DirectShow con ctypes (sin librerías extra), igual que los enumera OpenCV.
    """
    try:
        import ctypes
        from ctypes import POINTER, byref, c_void_p, c_ulong, c_long, c_wchar_p, WINFUNCTYPE, Structure

        class GUID(Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                        ("d", ctypes.c_ubyte * 8)]

        def guid(texto):
            g = GUID()
            ctypes.oledll.ole32.CLSIDFromString(c_wchar_p(texto), byref(g))
            return g

        def metodo(obj, i, *args):                  # función i de la tabla COM del objeto
            vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
            return WINFUNCTYPE(c_long, c_void_p, *args)(vtbl[i])

        ole32 = ctypes.windll.ole32
        hr_init = ole32.CoInitializeEx(None, 0)      # COINIT_MULTITHREADED, como OpenCV
        nombres = []
        try:
            dev_enum = c_void_p()
            if ole32.CoCreateInstance(byref(guid("{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}")), None, 1,
                                      byref(guid("{29840822-5B84-11D0-BD3B-00A0C911CE86}")), byref(dev_enum)) != 0:
                return []
            enum_mon = c_void_p()
            hr = metodo(dev_enum, 3, POINTER(GUID), POINTER(c_void_p), c_ulong)(
                dev_enum, byref(guid("{860BB310-5D01-11d0-BD3B-00A0C911CE86}")), byref(enum_mon), 0)
            metodo(dev_enum, 2)(dev_enum)
            if hr != 0 or not enum_mon:
                return []
            iid_bag = guid("{55272A00-42CB-11CE-8135-00AA004BB851}")
            while True:
                mon, n = c_void_p(), c_ulong()
                if metodo(enum_mon, 3, c_ulong, POINTER(c_void_p), POINTER(c_ulong))(
                        enum_mon, 1, byref(mon), byref(n)) != 0 or not mon:
                    break
                nombre = ""
                bag = c_void_p()
                if metodo(mon, 9, c_void_p, c_void_p, POINTER(GUID), POINTER(c_void_p))(
                        mon, None, None, byref(iid_bag), byref(bag)) == 0 and bag:
                    var = (ctypes.c_ubyte * 24)()           # VARIANT; el texto (BSTR) va en el byte 8
                    if metodo(bag, 3, c_wchar_p, c_void_p, c_void_p)(bag, "FriendlyName", var, None) == 0:
                        bstr = c_void_p.from_buffer(var, 8).value
                        nombre = ctypes.wstring_at(bstr) if bstr else ""
                        ctypes.windll.oleaut32.VariantClear(var)
                    metodo(bag, 2)(bag)
                metodo(mon, 2)(mon)
                nombres.append(nombre)
            metodo(enum_mon, 2)(enum_mon)
            return nombres
        finally:
            if hr_init in (0, 1):                       # S_OK / S_FALSE: hay que cerrar COM
                ole32.CoUninitialize()
    except Exception:
        return []


def elegir_webcam():
    """(índice, nombre) de la webcam a usar con CAP_DSHOW."""
    nombres = nombres_webcams()
    if WEBCAM_INDICE is not None:
        i = WEBCAM_INDICE
        return i, nombres[i] if i < len(nombres) else "?"
    for i, nombre in enumerate(nombres):
        if not any(p in nombre.lower() for p in WEBCAM_EVITAR):
            return i, nombre
    return 0, nombres[0] if nombres else "?"


def buscar_puerto_cam():
    """Puerto COM de la ESP32-CAM (adaptador CH340) o None."""
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            if p.vid == 0x1A86:
                return p.device
    except Exception:
        pass
    return None


def ip_guardada(defecto="192.168.1.72"):
    try:
        with open(ARCHIVO_IP) as f:
            return f.read().strip() or defecto
    except OSError:
        return defecto


def guardar_ip(ip):
    try:
        with open(ARCHIVO_IP, "w") as f:
            f.write(ip)
    except OSError:
        pass


def _separar_jpegs(buf):
    """Saca las fotos JPEG completas de buf. Devuelve (lista de bytes, resto del búfer)."""
    fotos = []
    while True:
        a = buf.find(b"\xff\xd8\xff")
        if a == -1:
            return fotos, buf[-2:]
        b = buf.find(b"\xff\xd9", a + 3)
        if b == -1:
            return fotos, buf[a:] if len(buf) - a < 300000 else b""
        fotos.append(buf[a:b + 2])
        buf = buf[b + 2:]


class LectorAuto(threading.Thread):

    def __init__(self, ip=None, puerto=None, al_llegar=None):
        super().__init__(daemon=True)
        self.al_llegar = al_llegar         # función(img) que recibe CADA cuadro en cuanto llega (opcional)
        self.ip = ip or ip_guardada()
        self.puerto_fijo = puerto          # "COM8" para forzar USB; None = automático
        self.cuadro = None
        self.numero = 0
        self.origen = "buscando cámara..."
        self.lock = threading.Lock()

    def _entregar(self, jpg):
        img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        if img is not None:
            with self.lock:
                self.cuadro = img
                self.numero += 1
            if self.al_llegar:
                self.al_llegar(img)
            return True
        return False

    def ultimo(self):
        with self.lock:
            return self.cuadro, self.numero

    # ------------------------------------------------------------ fuentes
    def _usb(self, puerto):
        import serial
        s = serial.Serial()
        s.port, s.baudrate, s.timeout = puerto, BAUDIOS_USB, 0.05     # lecturas cortas: el cuadro sale en cuanto llega
        s.dtr = False                       # sin esto, abrir el puerto reinicia la placa
        s.rts = False
        s.open()
        self.origen = "USB " + puerto
        print("Video por USB (%s)" % puerto)
        buf, ultimo, pedido = b"", time.time(), 0
        try:
            while time.time() - ultimo < SIN_VIDEO_S:
                if time.time() - pedido > 1:          # la CAM solo manda video mientras se lo pidan
                    s.write(b"U")
                    pedido = time.time()
                buf += s.read(max(1, s.in_waiting))
                fotos, buf = _separar_jpegs(buf)
                for jpg in fotos:
                    if self._entregar(jpg):
                        ultimo = time.time()
        finally:
            s.close()
        print("Por USB no llega video")

    def _wifi(self):
        url = "http://%s/stream" % self.ip
        self.origen = "WiFi " + self.ip
        print("Video por WiFi (%s)" % url)
        inicio = time.time()
        with urllib.request.urlopen(url, timeout=10) as resp:
            buf, ultimo = b"", time.time()
            while time.time() - ultimo < SIN_VIDEO_S:
                datos = resp.read(4096)
                if not datos:
                    break
                buf += datos
                fotos, buf = _separar_jpegs(buf)
                for jpg in fotos:
                    if self._entregar(jpg):
                        ultimo = time.time()
                # Si mientras tanto conectan el USB, se prefiere el USB
                if self.puerto_fijo is None and time.time() - inicio > 5 and buscar_puerto_cam():
                    print("Se conectó la CAM por USB: cambio a USB")
                    return
        print("Por WiFi no llega video")

    def _webcam(self, puerto_cam_al_iniciar):
        """Lee la webcam de la PC y entrega sus cuadros como si fueran fotos de la ESP32-CAM.

        Devuelve False si no hay webcam. Si mientras tanto se conecta una ESP32-CAM por USB, regresa para usarla.
        """
        indice, nombre = elegir_webcam()
        cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            return False
        self.origen = "USB webcam"
        print("Video por la webcam de la PC (índice %d: %s)" % (indice, nombre))
        ultimo, revisado = time.time(), time.time()
        try:
            while time.time() - ultimo < SIN_VIDEO_S:
                inicio = time.time()
                ok, img = cap.read()
                if ok and img is not None:
                    img = cv2.resize(img, (WEBCAM_ANCHO, WEBCAM_ALTO), interpolation=cv2.INTER_AREA)
                    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, WEBCAM_CALIDAD])
                    if ok and self._entregar(jpg.tobytes()):
                        ultimo = time.time()
                if time.time() - revisado > 5:            # ¿conectaron la ESP32-CAM? se prefiere ella
                    revisado = time.time()
                    puerto = buscar_puerto_cam()
                    if puerto and puerto != puerto_cam_al_iniciar:
                        print("Se conectó la CAM por USB: cambio a la CAM")
                        return True
                time.sleep(max(0.0, 1.0 / WEBCAM_FPS - (time.time() - inicio)))
        finally:
            cap.release()
        print("Por la webcam no llega video")
        return True

    def run(self):
        while True:
            puerto = self.puerto_fijo or buscar_puerto_cam()
            try:
                if puerto:
                    self._usb(puerto)
                    if self.puerto_fijo:
                        time.sleep(1)
                        continue
                if WEBCAM_ACTIVA and self._webcam(puerto):
                    continue
                if not self.puerto_fijo:
                    self._wifi()
            except Exception as e:
                print("Sin video (%s). Reintentando..." % e)
                self.origen = "sin video, reintentando..."
                time.sleep(2)
