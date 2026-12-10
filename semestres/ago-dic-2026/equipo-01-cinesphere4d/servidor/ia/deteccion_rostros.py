# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/deteccion_rostros.py
# Objetivo:  Leer el video de la ESP32-CAM por WiFi y marcar cada rostro con un recuadro verde y su % de confianza
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Corre en la PC (no en la placa). La PC y la ESP32-CAM deben estar en la misma red.
#   Requisitos:  py -3 -m pip install opencv-python numpy
#   Uso:         py -3 ia\deteccion_rostros.py [IP de la cámara]   (desde servidor/)
#   La IP aparece en la interfaz (ventana Conexión) o en la consola de la cámara.
#   Salir: tecla q o Esc.
#
# Detector: YuNet de OpenCV (cv2.FaceDetectorYN). Funciona con OpenCV 4.8+ y 5.x
# (OpenCV 5 ya no trae el lector de modelos Caffe que usaba el programa anterior).
# La primera vez descarga el modelo (~230 KB) a la carpeta modelos/.
#
import os
import sys
import threading
import time
import urllib.request

import cv2
import numpy as np

IP_CAMARA = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.72"
URL_STREAM = "http://%s/stream" % IP_CAMARA
UMBRAL = 0.70                 # confianza mínima para marcar un rostro (70 %)
ESCALA_VENTANA = 2.5          # el video llega chico (240x176): se amplía para verlo

CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos")
MODELO = os.path.join(CARPETA, "face_detection_yunet_2023mar.onnx")
URL_MODELO = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
              "face_detection_yunet/face_detection_yunet_2023mar.onnx")


def asegurar_modelo():
    if not os.path.exists(MODELO):
        os.makedirs(CARPETA, exist_ok=True)
        print("Descargando el modelo de rostros...")
        urllib.request.urlretrieve(URL_MODELO, MODELO)


class LectorVideo(threading.Thread):
    """Lee el video MJPEG en segundo plano y guarda solo el cuadro más nuevo."""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url = url
        self.cuadro = None
        self.numero = 0
        self.lock = threading.Lock()

    def run(self):
        while True:
            try:
                with urllib.request.urlopen(self.url, timeout=10) as resp:
                    print("Conectado al video de la cámara")
                    buf = b""
                    while True:
                        datos = resp.read(4096)
                        if not datos:
                            break
                        buf += datos
                        a = buf.find(b"\xff\xd8")
                        b = buf.find(b"\xff\xd9", a + 2)
                        while a != -1 and b != -1:
                            jpg, buf = buf[a:b + 2], buf[b + 2:]
                            img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                            if img is not None:
                                with self.lock:
                                    self.cuadro = img
                                    self.numero += 1
                            a = buf.find(b"\xff\xd8")
                            b = buf.find(b"\xff\xd9", a + 2)
                        if len(buf) > 500000:
                            buf = b""
            except Exception as e:
                print("Sin video (%s). Reintentando..." % e)
                time.sleep(2)

    def ultimo(self):
        with self.lock:
            return self.cuadro, self.numero


def detectar_y_dibujar(detector, img):
    h, w = img.shape[:2]
    detector.setInputSize((w, h))
    _, caras = detector.detect(img)
    total = 0
    if caras is not None:
        for cara in caras:
            x, y, cw, ch = cara[:4].astype(int)
            conf = float(cara[-1])
            if conf < UMBRAL:
                continue
            x1, y1 = max(0, x), max(0, y)
            x2, y2 = min(w - 1, x + cw), min(h - 1, y + ch)
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
            texto = "Rostro %.1f%%" % (conf * 100)
            y_txt = y1 - 8 if y1 - 8 > 12 else y2 + 18
            cv2.putText(img, texto, (x1, y_txt), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            total += 1
    return total


def main():
    asegurar_modelo()
    detector = cv2.FaceDetectorYN.create(MODELO, "", (320, 320), UMBRAL, 0.3, 50)
    print("Video de", URL_STREAM)
    lector = LectorVideo(URL_STREAM)
    lector.start()

    ultimo, fps, t_fps, n_fps = -1, 0.0, time.time(), 0
    titulo = "CineSphere - Deteccion de rostros"
    while True:
        cuadro, numero = lector.ultimo()
        if cuadro is None or numero == ultimo:
            if cv2.waitKey(10) & 0xFF in (ord("q"), 27):
                break
            continue
        ultimo = numero
        img = cv2.resize(cuadro, None, fx=ESCALA_VENTANA, fy=ESCALA_VENTANA, interpolation=cv2.INTER_LINEAR)
        rostros = detectar_y_dibujar(detector, img)
        n_fps += 1
        if time.time() - t_fps >= 1:
            fps, t_fps, n_fps = n_fps / (time.time() - t_fps), time.time(), 0
        cv2.putText(img, "Rostros: %d   FPS: %.1f" % (rostros, fps), (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imshow(titulo, img)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
