# ============================================
# Proyecto:  CineSphere
# Archivo:   servidor/ia/clasificador.py
# Objetivo:  Reconocer en una imagen escenas cítricas, de mar o de humo/viento con CLIP (sin entrenar nada)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# CLIP (openai/clip-vit-base-patch32) compara la imagen con frases de texto ("a photo of a lemon"...).
# Cada clase tiene varias frases; la clase "otro" (cuarto, persona, pared...) evita falsos positivos.
# Para agregar o ajustar lo que reconoce, solo edita CLASES (las frases van en inglés: CLIP las entiende mejor).
# La primera vez descarga el modelo (~600 MB) a la caché de Hugging Face; después funciona sin internet.
#
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

MODELO = "openai/clip-vit-base-patch32"

# Con todos los núcleos, torch acapara la CPU y el hilo que lee el video por USB se atrasa
# (se medía 1.4 cuadros/s en vez de 2.7). Con 2 hilos la IA tarda ~70 ms y el video no se pierde.
torch.set_num_threads(2)

# clase -> (nombre para mostrar, frases que la describen)
CLASES = {
    "citrico": ("Cítrico", [
        "a photo of a lemon", "a photo of an orange fruit", "a photo of a lime",
        "a photo of citrus fruits", "a photo of a grapefruit", "sliced oranges and lemons",
    ]),
    "mar": ("Mar", [
        "a photo of the sea", "ocean waves", "a beach with the ocean", "an underwater ocean scene",
        "a boat on the sea", "sea water splashing",
    ]),
    "humo_viento": ("Humo / viento", [
        "a photo of smoke", "thick fog", "a fire with smoke", "wind blowing the trees",
        "a storm with strong wind", "a tornado", "steam or mist in the air",
    ]),
    "otro": ("Nada", [
        "a photo of a room", "a photo of a person", "a white wall", "a desk with a computer",
        "an ordinary indoor scene", "a ceiling", "a blurry photo", "a dark photo",
    ]),
}


class Clasificador:

    def __init__(self, dispositivo=None):
        self.dispositivo = dispositivo or ("cuda" if torch.cuda.is_available() else "cpu")
        try:        # primero sin internet (ya descargado); si no está, lo descarga
            self.modelo = CLIPModel.from_pretrained(MODELO, local_files_only=True)
            self.procesador = CLIPProcessor.from_pretrained(MODELO, local_files_only=True)
        except OSError:
            self.modelo = CLIPModel.from_pretrained(MODELO)
            self.procesador = CLIPProcessor.from_pretrained(MODELO)
        self.modelo = self.modelo.to(self.dispositivo).eval()
        self.claves = list(CLASES)
        frases, self.dueno = [], []
        for i, clave in enumerate(self.claves):
            for frase in CLASES[clave][1]:
                frases.append(frase)
                self.dueno.append(i)
        self.dueno = np.array(self.dueno)
        with torch.no_grad():
            entrada = self.procesador(text=frases, return_tensors="pt", padding=True).to(self.dispositivo)
            texto = self.modelo.get_text_features(**entrada)
            if not isinstance(texto, torch.Tensor):           # transformers >= 5 devuelve un objeto
                texto = texto.pooler_output if hasattr(texto, "pooler_output") else texto[0]
            self.texto = texto / texto.norm(dim=-1, keepdim=True)
        self.escala = self.modelo.logit_scale.exp().item()

    def clasificar(self, imagen_bgr):
        """Devuelve {clave: probabilidad} (suman 1) para una imagen de OpenCV (BGR)."""
        rgb = Image.fromarray(imagen_bgr[:, :, ::-1])
        with torch.no_grad():
            entrada = self.procesador(images=rgb, return_tensors="pt").to(self.dispositivo)
            img = self.modelo.get_image_features(**entrada)
            if not isinstance(img, torch.Tensor):
                img = img.pooler_output if hasattr(img, "pooler_output") else img[0]
            img = img / img.norm(dim=-1, keepdim=True)
            prob = (self.escala * img @ self.texto.T).softmax(dim=-1)[0].cpu().numpy()
        # Probabilidad de cada clase = suma de las de sus frases
        return {clave: float(prob[self.dueno == i].sum()) for i, clave in enumerate(self.claves)}

    @staticmethod
    def nombre(clave):
        return CLASES[clave][0]
