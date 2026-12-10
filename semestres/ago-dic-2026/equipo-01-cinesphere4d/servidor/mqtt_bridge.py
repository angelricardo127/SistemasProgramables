# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/mqtt_bridge.py
# Objetivo:  Puente de la PC a la nube: sube a Firebase lo que detecta la IA (escena y %) sin frenar el video
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Se llama "mqtt_bridge" por la estructura original del proyecto (puente ESP32 -> nube). Hoy el ESP32 habla
# por Bluetooth con la interfaz, así que el puente sube a Firebase Realtime Database:
#   ia/detecciones/<clave>      cada cambio de escena (escena, nombre, confianza, probabilidades, origen)
#   estado_actual/ia            la última lectura de la IA (se actualiza cada ESTADO_CADA_S segundos)
#   eventos/<día>/<clave>       eventos sueltos que mande otro programa con PuenteFirebase.evento()
# Los presets, el historial de la IA automática y los eventos de humidificadores/ventiladores/motor los sube la
# interfaz JavaFX (es la que manda las órdenes al ESP32). Esquema completo: firebase/esquema.md.
#
# Configuración (no se sube a GitHub): firebase/config_local.json  {"databaseURL": "...", "llave": "llave_servicio.json"}
# Sin esa configuración o sin firebase-admin, el puente queda apagado y la detección funciona igual.
#   Probar la conexión (en servidor/):   .venv\Scripts\python.exe mqtt_bridge.py --probar
#
import json
import os
import queue
import threading
import time

CARPETA_FIREBASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "firebase")
CONFIG = os.path.join(CARPETA_FIREBASE, "config_local.json")
ESTADO_CADA_S = 2.0          # cada cuánto se actualiza estado_actual/ia como máximo


def _ahora():
    return int(time.time() * 1000), time.strftime("%Y-%m-%d %H:%M:%S")


class PuenteFirebase:
    """Sube datos a Firebase en un hilo aparte (si la red está lenta, el video y la IA no se frenan)."""

    def __init__(self):
        self.activo = False
        self.motivo = ""
        self._cola = queue.Queue(maxsize=500)
        self._ultimo_estado = 0.0
        self._db = None
        try:
            self._conectar()
            self.activo = True
            threading.Thread(target=self._trabajar, name="firebase", daemon=True).start()
            print("Firebase activo:", self.url, flush=True)
        except Exception as e:                    # sin configuración, sin librería o llave inválida
            self.motivo = str(e)
            print("Firebase apagado (%s). La detección sigue sin nube." % self.motivo, flush=True)

    def _conectar(self):
        if not os.path.isfile(CONFIG):
            raise RuntimeError("falta firebase/config_local.json; ver docs/firebase_guia.md")
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
        self.url = cfg.get("databaseURL", "").strip().rstrip("/")
        llave = os.path.join(CARPETA_FIREBASE, cfg.get("llave", "llave_servicio.json"))
        if not self.url.startswith("https://"):
            raise RuntimeError("databaseURL vacío en config_local.json")
        if not os.path.isfile(llave):
            raise RuntimeError("falta la llave " + os.path.basename(llave))
        import firebase_admin                      # aquí para que sin la librería todo lo demás funcione
        from firebase_admin import credentials, db
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(llave), {"databaseURL": self.url})
        self._db = db

    # ------------------------------------------------------------------ lo que se sube

    def deteccion(self, clave, nombre, confianza, prob, origen):
        """Cambio de escena: clave None = ya no se detecta nada."""
        t, fecha = _ahora()
        self._encolar("push", "ia/detecciones", {
            "t": t, "fecha": fecha,
            "escena": clave or "nada", "nombre": nombre,
            "confianza": round(float(confianza), 4),
            "probabilidades": {k: round(float(v), 4) for k, v in prob.items()},
            "origen_video": origen,
        })

    def estado(self, estado):
        """Última lectura de la IA (como /estado de la página local), como máximo cada ESTADO_CADA_S."""
        if time.time() - self._ultimo_estado < ESTADO_CADA_S:
            return
        self._ultimo_estado = time.time()
        t, fecha = _ahora()
        datos = dict(estado)
        datos.update({"t": t, "fecha": fecha})
        datos["escena"] = datos.get("escena") or "nada"
        self._encolar("set", "estado_actual/ia", datos)

    def evento(self, tipo, **datos):
        """Evento suelto (p. ej. de otro programa de la PC)."""
        t, fecha = _ahora()
        datos.update({"t": t, "fecha": fecha, "tipo": tipo, "origen": "servidor"})
        self._encolar("push", "eventos/" + time.strftime("%Y-%m-%d"), datos)

    # ------------------------------------------------------------------ hilo de subida

    def _encolar(self, modo, ruta, datos):
        if not self.activo:
            return
        try:
            self._cola.put_nowait((modo, ruta, datos))
        except queue.Full:
            pass                                    # sin internet un rato: se pierden las más viejas

    def _trabajar(self):
        avisado = False
        while True:
            modo, ruta, datos = self._cola.get()
            try:
                ref = self._db.reference(ruta)
                ref.push(datos) if modo == "push" else ref.set(datos)
                avisado = False
            except Exception as e:
                if not avisado:                     # un solo aviso hasta que vuelva a funcionar
                    print("Firebase: no se pudo subir (%s)" % e, flush=True)
                    avisado = True


def probar():
    puente = PuenteFirebase()
    if not puente.activo:
        print("No hay conexión:", puente.motivo)
        return 1
    t, fecha = _ahora()
    ref = puente._db.reference("prueba/conexion")
    ref.set({"t": t, "fecha": fecha, "desde": "servidor/mqtt_bridge.py"})
    print("Escrito y leído de Firebase:", ref.get())
    return 0


if __name__ == "__main__":
    import sys
    if "--probar" in sys.argv:
        sys.exit(probar())
    print("Uso: python mqtt_bridge.py --probar   (deteccion_efectos.py lo usa solo)")
