# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Gestionar la vista previa de cámara.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Vista previa efimera, solo en la PC del prototipo.
El capturador es el unico proceso que consulta la ESP32-S3.
La imagen se mantiene en RAM; no se guarda ni se sube a Firestore."""
import hmac
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

PORT = 8084
VIGENCIA = 12
DEMANDA = 8
MAX_JPEG = 150 * 1024

class Vista:
    def __init__(self, reloj=time.monotonic):
        self.reloj = reloj
        self.lock = threading.Lock()
        self.hasta = -1e20
        self.frame = None

    def pedir(self):
        with self.lock:
            ahora = self.reloj()
            self.hasta = ahora + DEMANDA
            if self.frame and ahora - self.frame[0] <= VIGENCIA:
                marca, datos, modo = self.frame
                return datos, modo, round(ahora-marca, 1)
            self.frame = None
            return None

    def activa(self):
        with self.lock:
            if self.reloj() >= self.hasta:
                self.frame = None
                return False
            return True

    def limpiar(self):
        with self.lock:
            self.frame = None

    def publicar(self, datos, modo):
        if (modo not in ('GUIA', 'CAPTURA') or not isinstance(datos, bytes)
                or not 0 < len(datos) <= MAX_JPEG
                or not datos.startswith(b'\xff\xd8') or not datos.endswith(b'\xff\xd9')):
            return False
        with self.lock:
            ahora = self.reloj()
            if ahora >= self.hasta:
                self.frame = None
                return False
            self.frame = (ahora, datos, modo)
            return True

def iniciar(vista, token):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(2)

        def log_message(self, *args):
            pass

        def do_GET(self):
            if (self.path != '/frame' or self.headers.get('Host') != f'127.0.0.1:{PORT}'
                    or not hmac.compare_digest(self.headers.get('X-SafeDrop-Vista', ''), token)):
                self.send_error(403)
                return
            frame = vista.pedir()
            datos, modo, edad = frame or (b'', 'ESPERA', 0)
            self.send_response(200 if frame else 204)
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(len(datos)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Vista-Modo', modo)
            self.send_header('X-Vista-Edad', str(edad))
            self.end_headers()
            try:
                self.wfile.write(datos)
            except OSError:
                pass
    srv = HTTPServer(('127.0.0.1', PORT), Handler)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    return srv

def consultar(token):
    # Destino fijo local; no aceptar URLs del navegador ni usar proxies.
    opener = build_opener(ProxyHandler({}))
    req = Request(f'http://127.0.0.1:{PORT}/frame',
                  headers={'X-SafeDrop-Vista': token})
    with opener.open(req, timeout=2) as r:
        if r.status == 204:
            return None
        datos = r.read(MAX_JPEG + 1)
        modo = r.headers.get('X-Vista-Modo')
        edad = float(r.headers.get('X-Vista-Edad', 'inf'))
        if (r.status != 200 or modo not in ('GUIA', 'CAPTURA') or not 0 <= edad <= VIGENCIA
                or len(datos) > MAX_JPEG or not datos.startswith(b'\xff\xd8')
                or not datos.endswith(b'\xff\xd9')):
            raise ValueError('Vista invalida')
        return datos, modo, edad
