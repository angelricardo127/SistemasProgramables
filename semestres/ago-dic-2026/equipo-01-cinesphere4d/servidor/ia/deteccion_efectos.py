# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/deteccion_efectos.py
# Objetivo:  Ver el video de la ESP32-CAM y reconocer escenas cítricas, de mar o de humo/viento para los efectos 4D
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Corre en la PC. La PC y la ESP32-CAM deben estar en la misma red.
#   Requisitos:  (en servidor/) py -3 -m venv .venv  y  .venv\Scripts\python.exe -m pip install -r requirements.txt
#   Uso (en servidor/):
#                .venv\Scripts\python.exe ia\deteccion_efectos.py                (automático: USB si la CAM está conectada, si no WiFi)
#                .venv\Scripts\python.exe ia\deteccion_efectos.py --ip 192.168.1.72   (IP para el WiFi; la muestra la interfaz)
#                .venv\Scripts\python.exe ia\deteccion_efectos.py COM8           (solo USB)
#   La interfaz lo abre con el botón "Probar cámara" de la ventana Conexión.
#   Salir: tecla q o Esc, o cerrar la ventana con la X (también se detiene la página).
#   --interfaz: sin ventana; la interfaz JavaFX muestra el video y la IA (lee http://localhost:8080/stream y /estado).
#
# Muestra el video con la escena reconocida y su porcentaje, y barras con la probabilidad de cada clase.
# Cuando una clase pasa su UMBRAL varios cuadros seguidos se considera "detectada" y se llama a
# al_detectar(); ahí es donde después se mandará la orden al ESP32 (efecto de cada clase por definir).
# Si Firebase está configurado (firebase/config_local.json), cada cambio de escena y el estado de la IA se suben
# a la nube con mqtt_bridge.py (ia/detecciones y estado_actual/ia). Sin configuración funciona igual.
#
import os
import sys
import threading
import time

# Abierto desde la interfaz (IntelliJ) Python a veces no ve las librerías instaladas con "pip --user":
# se agrega esa carpeta a mano para que encuentre OpenCV, torch, etc.
print("Python:", sys.executable, "%d.%d" % sys.version_info[:2], flush=True)
# ...\AppData\Local\Programs\Python\Python313\python.exe -> ...\AppData\Roaming\Python\Python313\site-packages
_appdata = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(sys.executable)))))
_EN_VENV = sys.prefix != sys.base_prefix      # con servidor/.venv no hace falta buscar nada
for _base in () if _EN_VENV else (os.environ.get("APPDATA"),
                                  os.path.join(os.path.expanduser("~"), "AppData", "Roaming"),
                                  os.path.join(_appdata, "Roaming")):
    if _base:
        _usuario = os.path.join(_base, "Python", "Python%d%d" % sys.version_info[:2], "site-packages")
        print("  buscando librerías en", _usuario, "->", os.path.isdir(_usuario), flush=True)
        if os.path.isdir(_usuario) and _usuario not in sys.path:
            sys.path.append(_usuario)
            print("Librerías de usuario:", _usuario, flush=True)

import cv2

# Este archivo vive en servidor/ia/: sus vecinos se importan directo y el puente a Firebase está en servidor/
_SERVIDOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVIDOR not in sys.path:
    sys.path.append(_SERVIDOR)

from clasificador import Clasificador
from fuente_video import LectorAuto, guardar_ip
from mqtt_bridge import PuenteFirebase
from pagina_video import PaginaVideo


def argumentos():
    """Devuelve (puerto forzado o None, IP o None)."""
    puerto, ip, args = None, None, sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--ip" and i + 1 < len(args):
            ip = args[i + 1]
        elif a.upper().startswith("COM"):
            puerto = a
        elif a.count(".") == 3 and (i == 0 or args[i - 1] != "--ip"):
            ip = a
    return puerto, ip

UMBRAL = {"citrico": 0.60, "mar": 0.60, "humo_viento": 0.60}   # confianza mínima por clase
CUADROS_SEGUIDOS = 2          # cuadros seguidos sobre el umbral para confirmar (evita parpadeos)
ESCALA_VENTANA = 2.5
COLORES = {"citrico": (0, 200, 255), "mar": (255, 160, 0), "humo_viento": (200, 200, 200), "otro": (90, 90, 90)}


def al_detectar(clave, confianza, prob=None, origen="", nube=None):
    """Se llama cuando cambia la escena detectada (clave None = ya no hay nada). La sube a Firebase si hay nube."""
    if nube is not None:
        nube.deteccion(clave, Clasificador.nombre(clave) if clave else "Nada", confianza, prob or {}, origen)
    if clave:
        print("DETECTADO: %s (%.0f %%)" % (Clasificador.nombre(clave), confianza * 100))
    else:
        print("Sin escena")


class VideoArchivo:
    """Analiza cuadros del video que reproduce la interfaz (ruta y segundo los manda la IA automática por /video).

    Así los bloques "IA automática" reaccionan a la película misma y no a lo que vea la cámara.
    El archivo se deja abierto entre pedidos; si el segundo pedido va poco adelante del anterior se avanza
    leyendo (más rápido que buscar en el archivo cada vez).
    """

    def __init__(self, ia, lock):
        self.ia = ia
        self.lock_ia = lock
        self.lock = threading.Lock()
        self.archivo = None
        self.cap = None
        self.pos = -1.0          # segundo del último cuadro leído

    def _cuadro(self, archivo, t):
        if archivo != self.archivo or self.cap is None:
            if self.cap is not None:
                self.cap.release()
            self.cap = cv2.VideoCapture(archivo)
            self.archivo, self.pos = archivo, -1.0
            if not self.cap.isOpened():
                self.cap = None
                raise RuntimeError("no se pudo abrir el video %s" % archivo)
            print("IA automática: analizando el video", archivo, flush=True)
        if not (0 <= t - self.pos < 2.0):          # salto (o hacia atrás): se busca el segundo
            self.cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000)
        img, ok = None, True
        while ok:                                  # avanza hasta el segundo pedido
            ok, img_nueva = self.cap.read()
            if not ok:
                break
            img = img_nueva
            self.pos = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            if self.pos >= t:
                break
        if img is None:
            raise RuntimeError("no hay cuadro en %.1f s" % t)
        return img

    def clasificar(self, archivo, t):
        with self.lock:
            img = self._cuadro(archivo, t)
        h, w = img.shape[:2]
        if w > 320:                                # CLIP mira 224x224: no hace falta el cuadro completo
            img = cv2.resize(img, (320, int(h * 320 / w)), interpolation=cv2.INTER_AREA)
        with self.lock_ia:
            prob = self.ia.clasificar(img)
        mejor = max(UMBRAL, key=lambda k: prob[k])
        escena = mejor if prob[mejor] >= UMBRAL[mejor] else None
        return {
            "listo": True,
            "origen": "video " + os.path.basename(archivo),
            "tiempo_video": round(t, 2),
            "escena": escena,
            "nombre": Clasificador.nombre(escena) if escena else "Nada",
            "confianza": round(prob[escena], 4) if escena else 0,
            "prob": {k: {"nombre": Clasificador.nombre(k), "p": round(v, 4)} for k, v in prob.items()},
        }


def dibujar(img, prob, activa):
    h, w = img.shape[:2]
    if activa:
        color = COLORES[activa]
        cv2.rectangle(img, (3, 3), (w - 4, h - 4), color, 6)
        texto = "%s %.1f%%" % (Clasificador.nombre(activa), prob[activa] * 100)
        cv2.putText(img, texto, (16, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 5)
        cv2.putText(img, texto, (16, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 2)
    # Barras de probabilidad de cada clase
    y = h - 22 * len(prob) - 8
    for clave, p in prob.items():
        cv2.rectangle(img, (10, y), (10 + int(160 * p), y + 16), COLORES[clave], -1)
        cv2.rectangle(img, (10, y), (170, y + 16), (255, 255, 255), 1)
        cv2.putText(img, "%s %3.0f%%" % (Clasificador.nombre(clave), p * 100), (178, y + 13),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        y += 22


def main():
    # --interfaz: lo abre la interfaz JavaFX (ventana "Cámara"). Sin ventana de OpenCV: la interfaz
    # lee el video y los resultados de http://localhost:8080 (/stream y /estado) y el programa
    # termina solo si la interfaz deja de preguntar.
    modo_interfaz = "--interfaz" in sys.argv
    print("Cargando la IA (CLIP)...")
    ia = Clasificador()
    nube = PuenteFirebase()                 # se apaga solo si no hay configuración
    puerto, ip = argumentos()
    if ip:
        guardar_ip(ip)                      # la próxima vez se usa sola
    pagina = PaginaVideo()
    lock_ia = threading.Lock()              # la cámara y el video de la interfaz comparten el modelo
    pagina.clasificar_video = VideoArchivo(ia, lock_ia).clasificar
    pagina.iniciar()
    # En modo interfaz cada cuadro se publica en cuanto llega (el video no espera a la IA)
    lector = LectorAuto(ip=ip, puerto=puerto, al_llegar=pagina.publicar if modo_interfaz else None)
    print("IA lista en", ia.dispositivo, "- buscando la cámara (USB o WiFi %s)" % lector.ip)
    lector.start()
    pagina.estado = {"listo": True, "origen": lector.origen, "escena": None, "prob": {}, "fps": 0}

    ultimo, activa, racha, candidata = -1, None, 0, None
    fps, t_fps, n_fps = 0.0, time.time(), 0
    titulo = "CineSphere - Deteccion de escenas"
    while True:
        if modo_interfaz and pagina.sin_clientes(20):
            print("La interfaz se cerró: fin")
            break
        cuadro, numero = lector.ultimo()
        if cuadro is None or numero == ultimo:
            pagina.estado["origen"] = lector.origen
            if modo_interfaz:
                time.sleep(0.02)
                continue
            if cv2.waitKey(10) & 0xFF in (ord("q"), 27):
                break
            if ultimo >= 0 and cv2.getWindowProperty(titulo, cv2.WND_PROP_VISIBLE) < 1:
                break
            continue
        ultimo = numero
        if modo_interfaz and pagina.video_activo():
            continue                         # la IA está analizando el video de la interfaz: la cámara espera
        with lock_ia:
            prob = ia.clasificar(cuadro)

        # Clase más probable que pase su umbral (o ninguna)
        mejor = max(UMBRAL, key=lambda k: prob[k])
        ahora = mejor if prob[mejor] >= UMBRAL[mejor] else None
        racha = racha + 1 if ahora == candidata else 1
        candidata = ahora
        if racha >= CUADROS_SEGUIDOS and candidata != activa:
            activa = candidata
            al_detectar(activa, prob[activa] if activa else 0, prob, lector.origen, nube)

        if time.time() - t_fps >= 1:          # cuadros de video por segundo
            fps, t_fps, n_fps = (numero - n_fps) / (time.time() - t_fps), time.time(), numero
        pagina.estado = {
            "listo": True,
            "origen": lector.origen,
            "fps": round(fps, 1),
            "escena": activa,
            "nombre": Clasificador.nombre(activa) if activa else "Nada",
            "confianza": round(prob[activa], 4) if activa else 0,
            "prob": {k: {"nombre": Clasificador.nombre(k), "p": round(v, 4)} for k, v in prob.items()},
        }
        nube.estado(pagina.estado)
        if modo_interfaz:
            continue                         # el video ya se publicó; la interfaz dibuja escena y barras

        img = cv2.resize(cuadro, None, fx=ESCALA_VENTANA, fy=ESCALA_VENTANA, interpolation=cv2.INTER_LINEAR)
        dibujar(img, prob, activa)
        h = img.shape[0]
        cv2.putText(img, "Video por " + lector.origen, (img.shape[1] - 260, h - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        pagina.publicar(img)
        cv2.imshow(titulo, img)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break
        # Cerrar la ventana con la X termina el programa (si no, imshow la volvía a abrir)
        if cv2.getWindowProperty(titulo, cv2.WND_PROP_VISIBLE) < 1:
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
