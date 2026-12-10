# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/pagina_video.py
# Objetivo:  Servidor local (http://localhost:8080) que entrega a la interfaz JavaFX el video y el resultado de la IA
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# La usa deteccion_efectos.py. Rutas:
#   /stream  video MJPEG (cada cuadro que analiza la IA)
#   /estado  JSON con la escena detectada, su confianza, la probabilidad de cada clase, el origen y los FPS
#   /video?archivo=RUTA&t=SEGUNDOS  JSON como /estado, pero del cuadro de ese segundo del video que reproduce
#            la interfaz (la IA automática de la línea de tiempo analiza la película, no la cámara)
#   /        página sencilla con el video (opcional)
# Hace falta porque el puerto USB de la cámara solo lo puede abrir un programa a la vez.
#
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

PUERTO = 8080

_PAGINA = b"""<!doctype html><html><head><meta charset="utf-8"><title>CineSphere - Camara</title>
<style>body{background:#14161c;color:#e6e8ee;font-family:Segoe UI,sans-serif;text-align:center}
img{max-width:95vw;border:1px solid #2b303d;border-radius:8px}</style></head>
<body><h2>CineSphere - Camara y deteccion de escenas</h2><img src="/stream"></body></html>"""


class PaginaVideo:

    def __init__(self, puerto=PUERTO):
        self.puerto = puerto
        self.jpg = None
        self.numero = 0
        self.cambio = threading.Condition()
        self.estado = {"listo": False}
        self.ultima_visita = time.time()
        self.clasificar_video = None   # función(archivo, segundos) -> dict como /estado (la pone deteccion_efectos)
        self.ultimo_video = 0.0        # cuándo se pidió /video por última vez

    def video_activo(self, segundos=3):
        """True si la interfaz está pidiendo cuadros del video (mientras, no hace falta analizar la cámara)."""
        return time.time() - self.ultimo_video < segundos

    def sin_clientes(self, segundos):
        """True si nadie ha pedido /estado ni /stream en esos segundos."""
        return time.time() - self.ultima_visita > segundos

    def publicar(self, img):
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self.cambio:
                self.jpg = buf.tobytes()
                self.numero += 1
                self.cambio.notify_all()

    def iniciar(self):
        pagina = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, objeto, codigo=200):
                datos = json.dumps(objeto, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def do_GET(self):
                pagina.ultima_visita = time.time()
                if self.path.startswith("/video"):
                    pagina.ultimo_video = time.time()
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    try:
                        if pagina.clasificar_video is None:
                            raise RuntimeError("la IA todavía no está lista")
                        self._json(pagina.clasificar_video(q.get("archivo", [""])[0], float(q.get("t", ["0"])[0])))
                    except Exception as e:
                        self._json({"error": str(e)}, 500)
                elif self.path.startswith("/estado"):
                    datos = json.dumps(pagina.estado, ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                elif self.path.startswith("/stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    visto = -1
                    try:
                        while True:
                            with pagina.cambio:
                                pagina.cambio.wait_for(lambda: pagina.numero != visto, timeout=5)
                                jpg, visto = pagina.jpg, pagina.numero
                            pagina.ultima_visita = time.time()
                            if jpg:
                                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                                                 % len(jpg) + jpg + b"\r\n")
                    except (ConnectionError, OSError):
                        return
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(_PAGINA)

        servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), Manejador)
        servidor.daemon_threads = True
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        print("Página del video: http://localhost:%d" % self.puerto)
        return "http://localhost:%d" % self.puerto
