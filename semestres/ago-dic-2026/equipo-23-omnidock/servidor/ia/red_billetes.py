# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  red_billetes.py
# Objetivo: Reconocer billetes con fotos tomadas DENTRO de la alcancía (poca
#           luz, la llanta tapa una parte y solo se ve un pedazo del billete).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
#
# Técnicas:
#   - Transferencia de aprendizaje: BankNote-Net (Microsoft, entrenada con 17
#     monedas, incluido el peso mexicano) describe la foto; nuestra red aprende
#     a distinguir los billetes con fotos de ESTA cámara.
#   - Descriptor propio de color sin brillo y de dibujo (no depende de la luz).
#   - Zona útil automática: descarta la llanta y la plataforma vacía.
#   - Cada foto se repite con otra luz, ruido, desenfoque y posición.
#   - Varias fotos por billete mientras avanza: se combina lo que dice cada una.
#   - Rechazo de lo desconocido, aunque la red parezca segura.

import os

import cv2
import numpy as np

CLASES = ["20", "50", "100", "200", "500", "nada"]
TIPOS = ["propia", "preentrenada", "ambas", "color", "conjunto"]  # color = BankNote-Net + color; conjunto = las 4 votan
MIEMBROS = ["propia", "preentrenada", "ambas", "color"]  # redes del conjunto (cada una con otra semilla)
ARCHIVO_ONNX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelo", "banknote_net.onnx")
BRILLO_MINIMO = 10      # promedio 0-255; menos que esto no hay información
FRACCION_BILLETE = 0.30  # parte iluminada de la zona útil: con billete ~0.53, sin billete (monedas, plataforma) ~0.16
# Valores estrictos: un rechazo solo pide volver a meter el billete, pero un error
# abona otro valor (por ejemplo $20 en vez de $200). Bájalos SOLO si el examen de
# calibrar.py da 0 EQUIVOCADOS y muchos rechazados, y vuelve a correr el examen.
PROB_MINIMA = 0.65      # probabilidad mínima de la denominación elegida
VENTAJA_MINIMA = 0.15   # diferencia mínima con la segunda opción
LEJANIA_MAXIMA = 1.4    # 1.0 = lo más lejos que quedó un billete bueno no visto en el entrenamiento
N_PROPIO = 364
N_COLOR = 172           # primeros valores del descriptor propio: color por zonas e histograma de color
PESO_COLOR = 1.5        # en la variante "color", cuánto pesa el color frente a BankNote-Net

_net = None


# ----------------------------------------------------------------- zona útil
def recortar(foto, zona):
    h, w = foto.shape[:2]
    x0, y0, x1, y1 = zona
    return foto[int(y0 * h):max(int(y1 * h), int(y0 * h) + 8), int(x0 * w):max(int(x1 * w), int(x0 * w) + 8)]


def calcular_zona(billetes, vacias):
    """Rectángulo (fracciones) donde aparece el billete: lo que cambia contra la foto vacía."""
    if not billetes or not vacias:
        return (0.0, 0.0, 1.0, 1.0)

    def media(fs):
        return np.mean([cv2.resize(cv2.GaussianBlur(f, (0, 0), 2), (160, 120)).astype(np.float32) for f in fs], axis=0)

    base = media(vacias)
    # cambio típico por pixel entre las fotos con billete y la vacía
    dif = np.median([np.abs(cv2.resize(cv2.GaussianBlur(b, (0, 0), 2), (160, 120)).astype(np.float32) - base).max(axis=2) for b in billetes], axis=0)
    umbral = max(10.0, 0.35 * np.percentile(dif, 90))
    m = cv2.morphologyEx((dif > umbral).astype(np.uint8), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return (0.0, 0.0, 1.0, 1.0)
    x, y, w, h, _ = st[1 + np.argmax(st[1:, 4])]
    if w < 40 or h < 30:
        return (0.0, 0.0, 1.0, 1.0)
    return (x / 160, y / 120, (x + w) / 160, (y + h) / 120)


def hay_billete(foto, zona):
    """True si hay algo (billete o papel) bajo la cámara; False si solo se ve la plataforma o las monedas."""
    z = cv2.resize(recortar(foto, zona), (80, 60), interpolation=cv2.INTER_AREA)
    return float((z.mean(axis=2) > 120).mean()) >= FRACCION_BILLETE


# --------------------------------------------------------------- descriptores
def descriptor_propio(zona_img):
    W, H = 160, 120
    img = cv2.resize(zona_img, (W, H), interpolation=cv2.INTER_AREA)
    img = cv2.GaussianBlur(img, (3, 3), 0).astype(np.float32)
    mx, my = W // 12, H // 12
    img = img[my:H - my, mx:W - mx]
    b, g, r = img[..., 0] + 6, img[..., 1] + 6, img[..., 2] + 6
    rg, bg = np.log(r / g), np.log(b / g)          # color sin brillo
    gris = (r + g + b) / 3
    chico = cv2.resize(gris, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    local = cv2.resize(cv2.GaussianBlur(chico, (0, 0), 3.5), gris.shape[::-1])
    rel = gris / local - 1                           # dibujo sin iluminación

    def rejilla(m, fx=4, fy=3):
        return cv2.resize(m, (fx, fy), interpolation=cv2.INTER_AREA).ravel()

    mayor = img.max(axis=2)
    util = (mayor < 250) & (mayor > 8)
    if util.sum() < 200:
        util[:] = True
    hist, _, _ = np.histogram2d(np.clip(rg[util], -1, 1), np.clip(bg[util], -1, 1), bins=12, range=[[-1, 1], [-1, 1]])
    hist = np.sqrt(hist / hist.sum()).ravel()
    color = np.concatenate([rejilla(rg), rejilla(bg), [np.median(rg[util]), np.median(bg[util]), rg[util].std(), bg[util].std()]])
    bordes = []
    for sigma in (1.0, 2.5):
        s = cv2.GaussianBlur(rel, (0, 0), sigma)
        gx, gy = cv2.Sobel(s, cv2.CV_32F, 1, 0), cv2.Sobel(s, cv2.CV_32F, 0, 1)
        mag, ang = np.hypot(gx, gy), np.mod(np.arctan2(gy, gx), np.pi)
        cual = (ang * (8 / np.pi)).astype(np.uint8) % 8
        v = np.concatenate([rejilla(mag * (cual == k)) for k in range(8)])
        bordes.append(v / (np.linalg.norm(v) + 1e-6))
    return np.concatenate([color * 3.0, hist, *bordes]).astype(np.float32)


def hay_preentrenada():
    return os.path.exists(ARCHIVO_ONNX)


def descriptor_preentrenado(zona_img):
    """BankNote-Net sobre dos recortes cuadrados, con la luz corregida."""
    global _net
    if _net is None:
        _net = cv2.dnn.readNetFromONNX(ARCHIVO_ONNX)
    x = zona_img.astype(np.float32)
    x = np.clip(x * (115.0 / max(x.mean(), 4.0)), 0, 255).astype(np.uint8)  # sube el brillo sin cambiar el color
    h, w = x.shape[:2]
    lado = min(h, w)
    esquinas = [(0, 0), (h - lado, w - lado)] if abs(h - w) > lado * 0.1 else [((h - lado) // 2, (w - lado) // 2)]
    sal = []
    for yy, xx in esquinas:
        _net.setInput(cv2.dnn.blobFromImage(x[yy:yy + lado, xx:xx + lado], 1 / 255.0, (224, 224), swapRB=True))
        v = _net.forward()[0]
        # 4 niveles de la red (256, 1664, 104/128... ): cada uno se normaliza aparte
        sal.append(np.concatenate([q / (np.linalg.norm(q) + 1e-6) for q in (v[:256], v[256:1920], v[1920:])]))
    return np.mean(sal, axis=0).astype(np.float32)


def describir(foto, zona, con_red=True):
    z = recortar(foto, zona)
    partes = [descriptor_propio(z)]
    if con_red:
        partes.append(descriptor_preentrenado(z))
    return np.concatenate(partes)


def variar(foto, rng):
    """Versión de la foto con otra luz, ruido, desenfoque y posición."""
    h, w = foto.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-5, 5), rng.uniform(0.95, 1.1))
    M[:, 2] += (rng.uniform(-0.07, 0.07) * w, rng.uniform(-0.07, 0.07) * h)
    x = cv2.warpAffine(foto, M, (w, h), borderMode=cv2.BORDER_REFLECT_101).astype(np.float32)
    if rng.random() < 0.6:
        x = cv2.GaussianBlur(x, (0, 0), rng.uniform(0.4, 1.6) * w / 160)
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot((xx - rng.uniform(0.25, 0.75) * w) / w, (yy - rng.uniform(0.25, 0.75) * h) / h)
    luz = np.exp(rng.uniform(np.log(0.3), np.log(1.35))) * (1 - rng.uniform(0, 0.5) * d)
    x = x * luz[..., None] * rng.uniform(0.96, 1.04, 3)
    x += rng.normal(0, rng.uniform(1, 6), x.shape)
    x = np.clip(x, 0, 255)
    x[..., (0, 2)] = np.floor(x[..., (0, 2)] / 8) * 8   # RGB565 pierde detalle con poca luz
    x[..., 1] = np.floor(x[..., 1] / 4) * 4
    return x.astype(np.uint8)


def generar_desconocidos(fotos, n=60, semilla=11):
    """Imágenes inventadas (manchas, rayas, papeles de color) para que la red aprenda
    que no todo lo que tiene color es un billete."""
    rng = np.random.default_rng(semilla)
    h, w = fotos[0].shape[:2]
    out = []
    for i in range(n):
        base = np.full((h, w, 3), rng.uniform(40, 235, 3), np.float32)
        if i % 3 == 0:
            base += cv2.GaussianBlur(rng.normal(0, 1, (h, w, 3)).astype(np.float32), (0, 0), rng.uniform(2, 20)) * rng.uniform(40, 400)
        elif i % 3 == 1:
            for _ in range(rng.integers(3, 30)):
                p, q = rng.integers(0, w, 2), rng.integers(0, h, 2)
                cv2.line(base, (int(p[0]), int(q[0])), (int(p[1]), int(q[1])), rng.uniform(0, 255, 3).tolist(), int(rng.integers(1, 12)))
        else:  # el dibujo de un billete con otro color
            f = fotos[rng.integers(len(fotos))]
            hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
            hsv[..., 0] = (hsv[..., 0].astype(int) + rng.integers(35, 145)) % 180
            base = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR).astype(np.float32)
        if i % 3 != 2:
            base *= rng.uniform(0.3, 0.9)
        out.append(np.clip(base + rng.normal(0, 4, (h, w, 3)), 0, 255).astype(np.uint8))
    return out


def extraer(fotos, zona, copias=8, semilla=7, avance=None):
    """Descriptores de cada foto y de sus variaciones: lista de matrices (copias+1, n)."""
    rng = np.random.default_rng(semilla)
    con_red, out = hay_preentrenada(), []
    for i, f in enumerate(fotos):
        out.append(np.array([describir(f, zona, con_red)] + [describir(variar(f, rng), zona, con_red) for _ in range(copias)]))
        if avance:
            avance(i + 1, len(fotos))
    return out


# ----------------------------------------------------------------- red neuronal
def _softmax(z):
    e = np.exp(z - z.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


class RedBilletes:
    def __init__(self, datos):
        self.d = datos
        self.clases = [str(c) for c in datos["clases"]]
        self.tipo = str(datos["tipo"])
        self.zona = tuple(float(q) for q in datos["zona"])
        self.miembros = []
        if self.tipo == "conjunto":  # varias redes guardadas en el mismo archivo con prefijo "i__"
            for i in range(int(datos["n_miembros"])):
                pre = f"{i}__"
                self.miembros.append(RedBilletes({k[len(pre):]: v for k, v in datos.items() if k.startswith(pre)}))

    # -- proyección de los descriptores según el tipo de red
    @staticmethod
    def _ajustar_proyeccion(X, tipo):
        d, partes = {}, []
        if tipo in ("propia", "ambas"):
            A = X[:, :N_PROPIO]
            d["m1"], d["s1"] = A.mean(0), A.std(0) + 0.02
            partes.append((A - d["m1"]) / d["s1"])
        if tipo == "color":
            A = X[:, :N_COLOR]
            d["m1"], d["s1"] = A.mean(0), (A.std(0) + 0.02) / PESO_COLOR
            partes.append((A - d["m1"]) / d["s1"])
        if tipo in ("preentrenada", "ambas", "color"):
            B = X[:, N_PROPIO:]
            d["m2"] = B.mean(0)
            C = B - d["m2"]
            _, vec = np.linalg.eigh(C.T @ C / len(C))
            d["P2"] = vec[:, ::-1][:, :min(96, len(C) - 1)].astype(np.float32)
            q = C @ d["P2"]
            d["s2"] = q.std(0) + 0.02 * q.std(0).max()
            partes.append(q / d["s2"])
        return d, np.concatenate(partes, axis=1)

    def _proyectar(self, x):
        d, partes = self.d, []
        if self.tipo in ("propia", "ambas"):
            partes.append((x[:N_PROPIO] - d["m1"]) / d["s1"])
        if self.tipo == "color":
            partes.append((x[:N_COLOR] - d["m1"]) / d["s1"])
        if self.tipo in ("preentrenada", "ambas", "color"):
            partes.append(((x[N_PROPIO:] - d["m2"]) @ d["P2"]) / d["s2"])
        return np.concatenate(partes)

    @classmethod
    def entrenar(cls, rasgos, etiquetas, grupos, tipo, zona, epocas=50, semilla=7):
        """rasgos: salida de extraer(); etiquetas y grupos (billete físico) por foto."""
        if tipo == "conjunto":
            subs = [cls.entrenar(rasgos, etiquetas, grupos, t, zona, epocas, semilla + 13 * i) for i, t in enumerate(MIEMBROS)]
            datos = {"clases": subs[0].d["clases"], "tipo": np.array("conjunto"), "zona": np.array(zona), "n_miembros": np.array(len(subs))}
            for i, s in enumerate(subs):
                datos.update({f"{i}__{k}": v for k, v in s.d.items()})
            return cls(datos)
        rng = np.random.default_rng(semilla)
        clases = [c for c in CLASES if c in set(etiquetas)]
        X = np.concatenate(rasgos)
        n = [len(r) for r in rasgos]
        y = np.repeat([clases.index(e) for e in etiquetas], n)
        nombres = sorted(set(grupos))
        gr = np.repeat([nombres.index(q) for q in grupos], n)
        proy, Z = cls._ajustar_proyeccion(X, tipo)
        peso = (len(y) / (len(clases) * np.bincount(y, minlength=len(clases))))[y]  # clases parejas
        k, oculta = len(clases), 48
        p = [rng.normal(0, 0.05, (Z.shape[1], oculta)), np.zeros(oculta), rng.normal(0, 0.05, (oculta, k)), np.zeros(k)]
        m, v, t = [np.zeros_like(q) for q in p], [np.zeros_like(q) for q in p], 0
        T = np.eye(k)[y] * 0.94 + 0.06 / k
        for ep in range(epocas):
            lr = 0.003 * (0.5 + 0.5 * np.cos(np.pi * ep / epocas))
            for lote in np.array_split(rng.permutation(len(Z)), max(1, len(Z) // 64)):
                A = Z[lote] * (rng.random((len(lote), Z.shape[1])) > 0.2) / 0.8
                H = np.maximum(A @ p[0] + p[1], 0)
                G = (_softmax(H @ p[2] + p[3]) - T[lote]) * peso[lote, None] / len(lote)
                B = (G @ p[2].T) * (H > 0)
                grad = [A.T @ B + 2e-3 * p[0], B.sum(0), H.T @ G + 2e-3 * p[2], G.sum(0)]
                t += 1
                for i in range(4):
                    m[i] = 0.9 * m[i] + 0.1 * grad[i]
                    v[i] = 0.999 * v[i] + 0.001 * grad[i] ** 2
                    p[i] = p[i] - lr * (m[i] / (1 - 0.9 ** t)) / (np.sqrt(v[i] / (1 - 0.999 ** t)) + 1e-8)
        # ¿qué tan lejos queda un billete bueno que no es exactamente el mismo?
        guarda = rng.permutation(len(Z))[:3000]
        ref = Z[guarda].astype(np.float32)
        nada = clases.index("nada") if "nada" in clases else -1
        lejos = []
        for i in rng.permutation(np.where(y != nada)[0])[:400]:
            otros = (gr[guarda] != gr[i]) & (y[guarda] == y[i])
            if not otros.any():
                otros = (np.abs(guarda - i) > max(n)) & (y[guarda] == y[i])
            if otros.any():
                lejos.append(np.sqrt(((ref[otros] - Z[i]) ** 2).mean(1)).min())
        limite = np.percentile(lejos, 97) * 1.05 if lejos else 1e9
        bueno = y[guarda] != nada
        return cls({"clases": np.array(clases), "tipo": np.array(tipo), "zona": np.array(zona), **proy,
                    "W1": p[0], "b1": p[1], "W2": p[2], "b2": p[3], "ref": ref[bueno], "ref_y": y[guarda][bueno], "limite": np.array(limite)})

    # -- uso
    def evaluar_rasgos(self, x):
        if self.miembros:
            # cada red vota con sus probabilidades; se promedian y la lejanía es la mediana
            evs = [m.evaluar_rasgos(x) for m in self.miembros]
            return np.mean([p for p, _ in evs], axis=0), float(np.median([l for _, l in evs]))
        d = self.d
        z = self._proyectar(x)
        prob = _softmax((np.maximum(z @ d["W1"] + d["b1"], 0) @ d["W2"] + d["b2"])[None])[0]
        dist = np.sqrt(((d["ref"] - z) ** 2).mean(1))
        # solo cuentan los billetes de la clase que eligió la red: si lo más parecido
        # es de otra denominación, la lejanía sube y se rechaza
        suya = d["ref_y"] == int(prob.argmax())
        lejania = dist[suya].min() / d["limite"] if suya.any() else 9.0
        if suya.any() and not suya.all() and dist[~suya].min() < dist[suya].min():
            lejania *= 1.3
        return prob, float(lejania)

    def evaluar(self, foto):
        """(probabilidades, lejanía) o (None, motivo) si la foto no sirve."""
        z = recortar(foto, self.zona)
        if z.mean() < BRILLO_MINIMO:
            return None, "foto demasiado oscura: revisa los LED"
        if (z.min(axis=2) > 245).mean() > 0.4:
            return None, "foto quemada: hay demasiada luz o reflejo"
        if not hay_billete(foto, self.zona):
            return None, "el billete todavía no llega a la cámara"
        return self.evaluar_rasgos(describir(foto, self.zona, self.tipo != "propia" and hay_preentrenada()))

    def decidir(self, evaluaciones):
        """Combina una o varias fotos del mismo billete: (clase o None, confianza, motivo)."""
        utiles = [e for e in evaluaciones if e[0] is not None]
        if not utiles:
            return None, 0.0, evaluaciones[-1][1] if evaluaciones else "sin foto"
        # las fotos del mismo billete se parecen: su evidencia suma, pero no completa
        s = sum(np.log(np.maximum(p, 1e-4)) for p, _ in utiles) * (1 if len(utiles) == 1 else 0.75)
        prob = _softmax(s[None])[0]
        orden = np.argsort(-prob)
        clase, conf = self.clases[orden[0]], float(prob[orden[0]])
        segunda = float(prob[orden[1]]) if len(orden) > 1 else 0.0
        lejania = float(np.median([l for _, l in utiles]))
        if clase == "nada":
            return None, conf, "no es un billete de la lista"
        if lejania > LEJANIA_MAXIMA:
            return None, conf, f"no se parece a los billetes del entrenamiento ({lejania:.2f})"
        if conf < PROB_MINIMA or conf - segunda < VENTAJA_MINIMA:
            return None, conf, f"duda entre ${clase} y ${self.clases[orden[1]]}"
        return clase, conf, f"lejanía {lejania:.2f}, {len(utiles)} foto(s)"

    def predecir(self, foto):
        return self.decidir([self.evaluar(foto)])

    def guardar(self, ruta):
        np.savez_compressed(ruta, **self.d)

    @classmethod
    def cargar(cls, ruta):
        with np.load(ruta, allow_pickle=False) as f:
            return cls({k: f[k] for k in f.files})


# ------------------------------------------------------------ examen y elección
def examen(rasgos, etiquetas, grupos, tipo, zona, fotos_por_billete=1):
    """Cada billete se prueba con una red que nunca lo vio.
    Devuelve (bien, rechazados, lista de equivocados, vistos)."""
    bien, rech, mal = 0, 0, []
    for g in sorted({q for q, e in zip(grupos, etiquetas) if e != "nada" and q != "sint"}):  # las sintéticas no se examinan
        fuera = [i for i in range(len(rasgos)) if grupos[i] == g and etiquetas[i] != "nada"]
        dentro = [i for i in range(len(rasgos)) if i not in fuera]
        if len({etiquetas[i] for i in dentro if etiquetas[i] != "nada"}) < len({e for e in etiquetas if e != "nada"}):
            continue
        red = RedBilletes.entrenar([rasgos[i] for i in dentro], [etiquetas[i] for i in dentro], [grupos[i] for i in dentro], tipo, zona, epocas=30)
        for c in sorted({etiquetas[i] for i in fuera}):
            idx = [i for i in fuera if etiquetas[i] == c]
            for a in range(0, len(idx), fotos_por_billete):
                clase, conf, _ = red.decidir([red.evaluar_rasgos(rasgos[i][0]) for i in idx[a:a + fotos_por_billete]])
                if clase is None:
                    rech += 1
                elif clase == c:
                    bien += 1
                else:
                    mal.append((g, c, clase, conf))
    return bien, rech, mal
