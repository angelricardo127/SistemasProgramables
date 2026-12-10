# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/camara_usb.py
# Objetivo:  Recibir en la PC el video de la ESP32-CAM por el cable USB (fotos JPEG seguidas por el puerto serie)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# La CAM (firmware/esp32cam, VIDEO_USB = True) manda cada foto JPEG por su USB a USB_BAUDRATE.
# Aquí se separan buscando el inicio (FF D8) y el fin (FF D9) de cada JPEG; los textos que imprime
# la placa entre foto y foto se ignoran. Mismo uso que LectorVideo (deteccion_rostros.py).
# Requisito: py -3 -m pip install pyserial
#
import threading
import time

import cv2
import numpy as np
import serial

BAUDIOS = 115200      # USB_BAUDRATE en firmware/esp32cam/config.py


class LectorSerial(threading.Thread):

    def __init__(self, puerto, baudios=BAUDIOS):
        super().__init__(daemon=True)
        self.puerto = puerto
        self.baudios = baudios
        self.cuadro = None
        self.numero = 0
        self.lock = threading.Lock()

    def run(self):
        while True:
            try:
                s = serial.Serial()
                s.port, s.baudrate, s.timeout = self.puerto, self.baudios, 0.5
                s.dtr = False          # sin esto, abrir el puerto reinicia la placa
                s.rts = False
                s.open()
                print("Leyendo el video por USB en", self.puerto)
                buf, pedido = b"", 0
                while True:
                    if time.time() - pedido > 1:      # la CAM solo manda video mientras se lo pidan
                        s.write(b"U")
                        pedido = time.time()
                    buf += s.read(8192)
                    a = buf.find(b"\xff\xd8\xff")
                    while a != -1:
                        b = buf.find(b"\xff\xd9", a + 3)
                        if b == -1:
                            break
                        img = cv2.imdecode(np.frombuffer(buf[a:b + 2], np.uint8), cv2.IMREAD_COLOR)
                        buf = buf[b + 2:]
                        if img is not None:
                            with self.lock:
                                self.cuadro = img
                                self.numero += 1
                        a = buf.find(b"\xff\xd8\xff")
                    if a == -1 and len(buf) > 2:
                        buf = buf[-2:]                 # solo texto: se descarta
                    elif len(buf) > 300000:
                        buf = b""
            except Exception as e:
                print("Sin video por USB (%s). Reintentando..." % e)
                time.sleep(2)

    def ultimo(self):
        with self.lock:
            return self.cuadro, self.numero
