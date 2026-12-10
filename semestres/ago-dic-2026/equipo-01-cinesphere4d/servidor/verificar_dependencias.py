# ============================================
# Proyecto:  cineSphere4D
# Archivo:   servidor/verificar_dependencias.py
# Objetivo:  Revisar (y si se pide, descargar) las librerías de requirements.txt y los modelos de la IA
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Lo usa interfaz/instalar.bat; también se puede correr a mano con el Python del entorno:
#     <venv>\Scripts\python.exe verificar_dependencias.py               revisa las librerías
#     <venv>\Scripts\python.exe verificar_dependencias.py --modelos     revisa también los modelos de la IA
#     <venv>\Scripts\python.exe verificar_dependencias.py --modelos --descargar   y descarga los que falten
#     --solo-modelos                                                     revisa solo los modelos (sin librerías)
# Código de salida: 0 = todo listo, 1 = falta algo.
#
import os
import re
import sys
from importlib import metadata

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")      # salida limpia en interfaz/instalar.bat
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
if "--descargar" not in sys.argv:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")                  # solo revisar: sin consultar internet

AQUI = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = os.path.join(AQUI, "requirements.txt")
CLIP = "openai/clip-vit-base-patch32"                      # el mismo que usa ia/clasificador.py
YUNET = os.path.join(AQUI, "ia", "modelos", "face_detection_yunet_2023mar.onnx")   # ia/deteccion_rostros.py
URL_YUNET = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
             "face_detection_yunet/face_detection_yunet_2023mar.onnx")

try:        # pip trae "packaging": sirve para revisar versiones mínimas como opencv-python>=4.8
    from pip._vendor.packaging.requirements import Requirement
except ImportError:
    Requirement = None


def leer_requirements():
    """Devuelve las líneas útiles de requirements.txt (sin comentarios ni líneas vacías)."""
    with open(REQUIREMENTS, encoding="utf-8") as f:
        lineas = [l.split("#")[0].strip() for l in f]
    return [l for l in lineas if l]


def revisar_librerias():
    """Imprime cada librería con su versión instalada; devuelve True si no falta ninguna."""
    ok = True
    for linea in leer_requirements():
        nombre = re.match(r"[A-Za-z0-9_.\-]+", linea).group(0)
        try:
            version = metadata.version(nombre)
        except metadata.PackageNotFoundError:
            print("  [FALTA] %s" % linea)
            ok = False
            continue
        if Requirement is not None and not Requirement(linea).specifier.contains(version, prereleases=True):
            print("  [VIEJA] %s (instalada %s)" % (linea, version))
            ok = False
        else:
            print("  [OK]    %s %s" % (nombre, version))
    return ok


def revisar_modelos(descargar):
    """Revisa CLIP (caché de Hugging Face) y YuNet (ia/modelos); con descargar=True baja los que falten."""
    ok = True
    try:
        from transformers import CLIPModel, CLIPProcessor
        try:
            CLIPProcessor.from_pretrained(CLIP, local_files_only=True)
            CLIPModel.from_pretrained(CLIP, local_files_only=True)
            print("  [OK]    modelo de escenas CLIP (%s)" % CLIP)
        except OSError:
            if descargar:
                print("  Descargando CLIP (~600 MB, solo la primera vez)...")
                CLIPProcessor.from_pretrained(CLIP)
                CLIPModel.from_pretrained(CLIP)
                print("  [OK]    modelo de escenas CLIP descargado")
            else:
                print("  [FALTA] modelo de escenas CLIP (se descarga solo al abrir la IA o con interfaz/instalar.bat)")
                ok = False
    except ImportError:
        print("  [FALTA] transformers: no se puede revisar CLIP")
        ok = False

    if os.path.isfile(YUNET):
        print("  [OK]    modelo de rostros YuNet")
    elif descargar:
        import urllib.request
        os.makedirs(os.path.dirname(YUNET), exist_ok=True)
        print("  Descargando el modelo de rostros (~230 KB)...")
        urllib.request.urlretrieve(URL_YUNET, YUNET)
        print("  [OK]    modelo de rostros YuNet descargado")
    else:
        print("  [FALTA] modelo de rostros YuNet (ia/modelos/)")
        ok = False
    return ok


def main():
    if "--solo-modelos" in sys.argv:            # interfaz/instalar.bat ya revisó las librerías en el paso anterior
        sys.exit(0 if revisar_modelos("--descargar" in sys.argv) else 1)
    print("  Python %d.%d.%d en %s" % (sys.version_info[:3] + (sys.prefix,)))
    ok = revisar_librerias()
    if "--modelos" in sys.argv:
        if ok:
            ok = revisar_modelos("--descargar" in sys.argv)
        else:
            print("  (los modelos se revisan cuando estén todas las librerías)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
