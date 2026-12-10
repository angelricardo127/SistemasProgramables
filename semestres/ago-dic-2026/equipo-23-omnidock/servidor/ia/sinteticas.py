# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  sinteticas.py
# Objetivo: Fotos sintéticas de billetes "como las vería la cámara" a partir de
#           las imágenes oficiales de Banxico, para entrenar con más ejemplos.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
"""
Las imágenes oficiales (frente y vuelta de cada billete) van en ia/referencias/
con nombres 20_Anv.png, 20_Rev.png ... 500_Rev.png. No se suben al repositorio:
Banxico pide autorización para reproducir imágenes de billetes.

Cada foto sintética imita la cámara de la alcancía:
  - geometría: el billete se ve ~2.7 veces más grande que la imagen oficial
    (1.8x a 4x), girado hasta ±25°, por cualquier extremo, con la cámara inclinada;
  - color: el tinte de la cámara (promedio de las fotos reales contra las oficiales);
  - luz: la mancha de los LED y la sombra de la llanta, copiadas de fotos reales
    de CUALQUIER denominación (así la luz no delata cuál billete es);
  - fondo: la foto de la ranura vacía donde no hay billete;
  - desenfoque, ruido y la pérdida de color del formato RGB565.
"""
import os

import cv2
import numpy as np

VALORES = ["20", "50", "100", "200", "500"]
CARPETA_REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "referencias")


def hay_referencias(carpeta=CARPETA_REF):
    return all(os.path.exists(os.path.join(carpeta, f"{c}_{l}.png")) for c in VALORES for l in ("Anv", "Rev"))


def _ref(carpeta, c, lado):
    im = cv2.imread(os.path.join(carpeta, f"{c}_{lado}.png"))
    if im.shape[0] > im.shape[1]:  # $50 y $100 vienen verticales
        im = cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)
    return im.astype(np.float32)


def generar(fotos, etiquetas, vacias, por_clase=60, semilla=21, carpeta=CARPETA_REF):
    """Devuelve (imágenes 160x120, etiquetas)."""
    rng = np.random.default_rng(semilla)
    reales = [f.astype(np.float32) for f, e in zip(fotos, etiquetas) if e != "nada"]
    refs = {c: [_ref(carpeta, c, "Anv"), _ref(carpeta, c, "Rev")] for c in VALORES}
    m_real = np.mean([f.reshape(-1, 3).mean(0) for f in reales], axis=0)
    m_ref = np.mean([r.reshape(-1, 3).mean(0) for rs in refs.values() for r in rs], axis=0)
    tinte = m_real / m_ref
    luces = []
    for f in reales:
        g = cv2.GaussianBlur(f.mean(axis=2), (0, 0), 9)
        luces.append(g / (np.median(g) + 1e-3))
    T0 = np.array([[1, 0, -80], [0, 1, -60], [0, 0, 1]], float)

    def vista(c):
        r = refs[c][rng.integers(2)]
        rh, rw = r.shape[:2]
        cx, cy = rng.uniform(0.15, 0.85) * rw, rng.uniform(0.25, 0.75) * rh
        esc = np.exp(rng.uniform(np.log(1.8), np.log(4.0)))
        ang = rng.normal(0, 12) + 180 * rng.integers(2)
        M = cv2.getRotationMatrix2D((cx, cy), ang, esc)
        M[:, 2] += (80 - cx, 60 - cy)
        P = np.linalg.inv(T0) @ np.array([[1, 0, 0], [0, 1, 0], [rng.uniform(-0.35, 0.35) / 160, 0, 1]]) @ T0
        img = cv2.warpPerspective(r, P @ np.vstack([M, [0, 0, 1]]), (160, 120), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=(-1, -1, -1))
        fuera = img[..., 0] < 0
        img = cv2.GaussianBlur(np.maximum(img, 0), (0, 0), rng.uniform(0.8, 1.8))
        img = img * tinte * rng.uniform(0.92, 1.08, 3)
        img = img * (luces[rng.integers(len(luces))] * rng.uniform(0.7, 1.2))[..., None]
        if vacias:
            fondo = cv2.resize(vacias[rng.integers(len(vacias))], (160, 120)).astype(np.float32)
            img[fuera] = fondo[fuera]
        img += rng.normal(0, 3, img.shape)
        img = np.clip(img, 0, 255)
        img[..., (0, 2)] = np.floor(img[..., (0, 2)] / 8) * 8
        img[..., 1] = np.floor(img[..., 1] / 4) * 4
        return img.astype(np.uint8)

    imgs, ets = [], []
    for c in VALORES:
        for _ in range(por_clase):
            imgs.append(vista(c))
            ets.append(c)
    return imgs, ets
