# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: analizador_ia.py
# Objetivo: Procesamiento de imágenes e inteligencia artificial
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================
import os
import urllib.request
from collections import deque
import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

URL_YUNET = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
URL_SFACE = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"

RUTA_YUNET = os.path.join(BASE_DIR, "face_detection_yunet_2023mar.onnx")
RUTA_SFACE = os.path.join(BASE_DIR, "face_recognition_sface_2021dec.onnx")


def _asegurar_modelos_onnx():
    for ruta, url, nombre in (
        (RUTA_YUNET, URL_YUNET, "Detector facial YuNet"),
        (RUTA_SFACE, URL_SFACE, "Reconocedor biométrico SFace"),
    ):
        if not os.path.exists(ruta) or os.path.getsize(ruta) < 10000:
            print(f"[INFO] Descargando {nombre} (solo ocurre una vez)...")
            urllib.request.urlretrieve(url, ruta)
            print(f"[✓] {nombre} descargado correctamente.")


class AnalizadorIA:
    def __init__(self, umbral_confianza=0.42, umbral_mantener=0.37, ventana_votos=5):
        # En similitud coseno SFace: MÁS ALTO = MÁS PARECIDO (rango 0.0 a 1.0)
        # Oficial OpenCV para misma persona: >= 0.363
        self.umbral_entrada = umbral_confianza
        self.umbral_activo = umbral_mantener

        self.historial_votos = deque(maxlen=ventana_votos)
        self.ultimo_nombre = None
        self.nombre_confirmado = None
        self.frames_sin_familiar = 0

        _asegurar_modelos_onnx()

        self.detector = cv2.FaceDetectorYN.create(
            RUTA_YUNET,
            "",
            (320, 240),
            score_threshold=0.75,
            nms_threshold=0.3,
            top_k=50,
        )
        self.recognizer = cv2.FaceRecognizerSF.create(RUTA_SFACE, "")

        # Banco de vectores biométricos de 128 dimensiones por persona
        self.base_datos_firmas = {
            "Monse": [],
            "Ian": [],
        }

        self._cargar_dataset()

    def _extraer_firma(self, imagen_bgr, agregar_borde=False):
        if imagen_bgr is None or imagen_bgr.size == 0:
            return None

        if agregar_borde:
            imagen_bgr = cv2.copyMakeBorder(
                imagen_bgr, 70, 70, 70, 70, cv2.BORDER_REPLICATE
            )

        h, w = imagen_bgr.shape[:2]
        self.detector.setInputSize((w, h))
        _, rostros = self.detector.detect(imagen_bgr)

        if rostros is None or len(rostros) == 0:
            return None

        # Toma el rostro principal (mayor área)
        rostro_principal = max(rostros, key=lambda r: r[2] * r[3])
        rostro_alineado = self.recognizer.alignCrop(imagen_bgr, rostro_principal)
        firma = self.recognizer.feature(rostro_alineado)
        return firma

    def _cargar_dataset(self):
        carpetas = {
            "Monse": os.path.join(BASE_DIR, "dataset", "Monserrat"),
            "Ian": os.path.join(BASE_DIR, "dataset", "Ian"),
        }

        for nombre, ruta_carpeta in carpetas.items():
            if not os.path.exists(ruta_carpeta):
                continue

            for archivo in sorted(os.listdir(ruta_carpeta)):
                if not archivo.lower().endswith((".jpg", ".jpeg", ".png")):
                    continue

                ruta_img = os.path.join(ruta_carpeta, archivo)
                img = cv2.imread(ruta_img)
                if img is None:
                    continue

                # Extrae firma con borde (para fotos recortadas) y sin borde
                firma = self._extraer_firma(img, agregar_borde=True)
                if firma is None:
                    firma = self._extraer_firma(img, agregar_borde=False)

                if firma is not None:
                    self.base_datos_firmas[nombre].append(firma)
                    # También guarda la versión espejo para cubrir ambos perfiles
                    img_espejo = cv2.flip(img, 1)
                    firma_espejo = self._extraer_firma(img_espejo, agregar_borde=True)
                    if firma_espejo is not None:
                        self.base_datos_firmas[nombre].append(firma_espejo)

        total_monse = len(self.base_datos_firmas["Monse"])
        total_ian = len(self.base_datos_firmas["Ian"])
        self.modelo_cargado = (total_monse + total_ian) > 0

        if self.modelo_cargado:
            print(
                f"[✓ IA] Biometría SFace lista -> Monse: {total_monse} firmas | Ian: {total_ian} firmas "
                f"(Entrada >= {self.umbral_entrada:.2f} | Activo >= {self.umbral_activo:.2f})"
            )
        else:
            print(
                "[!] Advertencia: No se encontraron rostros válidos en dataset/Monserrat ni dataset/Ian."
            )

    def _comparar_firma(self, firma_actual):
        mejor_nombre = None
        mejor_similitud = 0.0

        for nombre, lista_firmas in self.base_datos_firmas.items():
            if not lista_firmas:
                continue

            puntajes = [
                self.recognizer.match(
                    firma_actual, f_ref, cv2.FaceRecognizerSF_FR_COSINE
                )
                for f_ref in lista_firmas
            ]
            puntajes.sort(reverse=True)
            # Promedio de las 3 mejores coincidencias para evitar falsos positivos
            top_k = puntajes[: min(3, len(puntajes))]
            similitud = float(sum(top_k) / len(top_k))

            if similitud > mejor_similitud:
                mejor_similitud = similitud
                mejor_nombre = nombre

        return mejor_nombre, mejor_similitud

    def _suavizar_familiar(self, es_familiar_frame):
        self.historial_votos.append(1 if es_familiar_frame else 0)
        votos_positivos = sum(self.historial_votos)
        return votos_positivos >= (len(self.historial_votos) // 2) + 1

    def _registrar_ausencia(self):
        self.frames_sin_familiar += 1
        if self.frames_sin_familiar > 3:
            self.nombre_confirmado = None
            self.ultimo_nombre = None

    def evaluar_rostro(self, imagen):
        if imagen is None:
            self._suavizar_familiar(False)
            self._registrar_ausencia()
            return False, False, imagen

        try:
            h, w = imagen.shape[:2]
            self.detector.setInputSize((w, h))
            _, rostros = self.detector.detect(imagen)

            if rostros is not None and len(rostros) > 0:
                hay_familiar_crudo = False
                hay_desconocido_crudo = False
                nombre_detectado_frame = None

                for rostro in rostros:
                    x, y, rw, rh = (
                        int(rostro[0]),
                        int(rostro[1]),
                        int(rostro[2]),
                        int(rostro[3]),
                    )

                    if self.modelo_cargado:
                        rostro_alineado = self.recognizer.alignCrop(imagen, rostro)
                        firma_actual = self.recognizer.feature(rostro_alineado)
                        candidato, similitud = self._comparar_firma(firma_actual)

                        if self.nombre_confirmado == candidato and candidato is not None:
                            umbral_aplicado = self.umbral_activo
                            modo = "Activo"
                        else:
                            umbral_aplicado = self.umbral_entrada
                            modo = "Entrada"

                        print(
                            f"[IA DEBUG] Candidato: {candidato} | Similitud: {similitud:.3f} (Mínimo {modo}: {umbral_aplicado:.2f})"
                        )

                        if candidato is not None and similitud >= umbral_aplicado:
                            es_familiar = True
                            nombre_detectado_frame = candidato
                            color = (0, 255, 0)
                            etiqueta = f"{candidato} ({int(similitud * 100)}%)"
                        else:
                            es_familiar = False
                            color = (0, 0, 255)
                            etiqueta = f"Desconocido ({int(max(0, similitud) * 100)}%)"
                    else:
                        es_familiar = False
                        color = (0, 0, 255)
                        etiqueta = "Sin dataset"

                    if es_familiar:
                        hay_familiar_crudo = True
                    else:
                        hay_desconocido_crudo = True

                    cv2.rectangle(
                        imagen,
                        (max(0, x), max(0, y)),
                        (min(w, x + rw), min(h, y + rh)),
                        color,
                        2,
                    )
                    cv2.putText(
                        imagen,
                        etiqueta,
                        (max(0, x), max(15, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.48,
                        color,
                        2,
                    )

                frame_seguro = hay_familiar_crudo and not hay_desconocido_crudo
                familiar_estable = self._suavizar_familiar(frame_seguro)

                if familiar_estable and nombre_detectado_frame is not None:
                    self.nombre_confirmado = nombre_detectado_frame
                    self.ultimo_nombre = nombre_detectado_frame
                    self.frames_sin_familiar = 0
                else:
                    self._registrar_ausencia()

                return True, familiar_estable, imagen

        except Exception as e:
            print(f"[X IA] Error general: {e}")

        self._suavizar_familiar(False)
        self._registrar_ausencia()
        return False, False, imagen