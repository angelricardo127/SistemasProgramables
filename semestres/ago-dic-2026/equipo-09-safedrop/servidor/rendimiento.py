# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Registrar tiempos de procesamiento.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Utilidades de rendimiento V4.4, sin dependencias externas."""
import shutil
from pathlib import Path

MIN_LIBRE = 100 * 1024 * 1024
MAX_JPG = 100 * 1024

def siguiente_captura(inicio, terminado, correcta=True):
    """Una solicitud a la vez; respetar pausa tras finalizar o fallar."""
    if not correcta:
        return terminado + 2.0
    return max(inicio + 2.0, terminado + 0.75)

def espacio_suficiente(*rutas, minimo=MIN_LIBRE):
    return all(shutil.disk_usage(ruta).free >= minimo for ruta in rutas)

def jpeg_acotado(encoder, maximo=MAX_JPG):
    """El encoder recibe calidad y devuelve bytes o None."""
    for calidad in (75, 65, 55, 45):
        datos = encoder(calidad)
        if (isinstance(datos, bytes) and 0 < len(datos) <= maximo
                and datos.startswith(b'\xff\xd8') and datos.endswith(b'\xff\xd9')):
            return datos
    return None
