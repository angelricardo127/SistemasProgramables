# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo:   capturar_rostros.py
# Objetivo: Toma fotos con el cual el modelo de la IA identificara quien es quien.
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================

import os
import socket
import time
import cv2
import numpy as np
import requests
from requests.adapters import HTTPAdapter
from analizador_ia import RUTA_YUNET, _asegurar_modelos_onnx

IP_CAMARA = "192.168.137.224"  # Verifica que coincida con la IP de tu ESP32-CAM
IP_HOTSPOT_PC = "192.168.137.1"
META_FOTOS = 25
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class AdaptadorInterfazLocal(HTTPAdapter):
    def __init__(self, ip_origen, **kwargs):
        self.source_address = (ip_origen, 0)
        super().__init__(**kwargs)

    def init_poolmanager(self, *args, **kwargs):
        kwargs["source_address"] = self.source_address
        return super().init_poolmanager(*args, **kwargs)


def crear_sesion():
    sesion = requests.Session()
    sesion.trust_env = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((IP_HOTSPOT_PC, 0))
        s.close()
        sesion.mount("http://192.168.137.", AdaptadorInterfazLocal(IP_HOTSPOT_PC))
    except Exception:
        pass
    return sesion


def main():
    _asegurar_modelos_onnx()

    print("==============================================")
    print(" CAPTURA BIOMÉTRICA DESDE ESP32-CAM (25 FOTOS)")
    print("==============================================")
    opcion = input("¿A quién vas a registrar? (1 = Monse, 2 = Ian): ").strip()

    if opcion == "1":
        nombre_carpeta = "Monserrat"
        etiqueta_ui = "Monse"
    elif opcion == "2":
        nombre_carpeta = "Ian"
        etiqueta_ui = "Ian"
    else:
        print("[X] Opción inválida. Escribe 1 o 2.")
        return

    carpeta_destino = os.path.join(BASE_DIR, "dataset", nombre_carpeta)
    os.makedirs(carpeta_destino, exist_ok=True)

    existentes = [
        f
        for f in os.listdir(carpeta_destino)
        if f.lower().endswith((".jpg", ".jpeg", ".png"))
    ]
    print(f"Fotos actuales en {nombre_carpeta}: {len(existentes)}")

    if len(existentes) > 0:
        limpiar = input(
            "¿Borrar fotos anteriores antes de capturar? (s/n) [s]: "
        ).strip().lower()
        if limpiar != "n":
            for f in existentes:
                os.remove(os.path.join(carpeta_destino, f))
            existentes = []
            print("[INFO] Fotos anteriores eliminadas.")

    detector = cv2.FaceDetectorYN.create(
        RUTA_YUNET, "", (320, 240), score_threshold=0.75, nms_threshold=0.3, top_k=10
    )

    sesion = crear_sesion()
    url_foto = f"http://{IP_CAMARA}:8080/foto"

    capturadas = 0
    indice_archivo = len(existentes) + 1
    ultimo_guardado = 0.0

    print(f"\n[INFO] Conectando a {url_foto} ...")
    print("[INFO] Mira de frente y gira un poco la cabeza. Presiona 'Q' para salir.\n")

    while capturadas < META_FOTOS:
        try:
            res = sesion.get(
                url_foto, timeout=(3.0, 4.0), headers={"Connection": "close"}
            )
            if res.status_code != 200:
                continue

            img_np = np.frombuffer(res.content, dtype=np.uint8)
            cuadro = cv2.imdecode(img_np, cv2.IMREAD_COLOR)
            if cuadro is None:
                continue

            vista = cuadro.copy()
            h, w = cuadro.shape[:2]
            detector.setInputSize((w, h))
            _, rostros = detector.detect(cuadro)

            if rostros is not None and len(rostros) > 0:
                rostro = max(rostros, key=lambda r: r[2] * r[3])
                x, y, rw, rh = (
                    int(rostro[0]),
                    int(rostro[1]),
                    int(rostro[2]),
                    int(rostro[3]),
                )
                cv2.rectangle(vista, (x, y), (x + rw, y + rh), (0, 255, 0), 2)

                ahora = time.time()
                if ahora - ultimo_guardado >= 0.30:
                    # Guarda el cuadro completo limpio para que SFace conserve los 5 puntos faciales
                    ruta_img = os.path.join(
                        carpeta_destino,
                        f"{etiqueta_ui.lower()}_{indice_archivo:04d}.jpg",
                    )
                    cv2.imwrite(ruta_img, cuadro)
                    capturadas += 1
                    indice_archivo += 1
                    ultimo_guardado = ahora
                    print(f"[✓] {etiqueta_ui}: {capturadas}/{META_FOTOS} fotos guardadas")

            cv2.putText(
                vista,
                f"{etiqueta_ui}: {capturadas}/{META_FOTOS}",
                (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 0),
                2,
            )
            cv2.imshow("Captura ESP32-CAM (Presiona Q para salir)", vista)

            if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q")):
                break

        except Exception as e:
            print(f"[WARN] Esperando cámara ({IP_CAMARA}): {e}")
            time.sleep(0.3)

    cv2.destroyAllWindows()
    print(f"\n[LISTO] {capturadas} fotos guardadas para {etiqueta_ui}.")
    print("Ya puedes iniciar directo: python servidor_ia.py (no requiere entrenar_modelo.py).")


if __name__ == "__main__":
    main()