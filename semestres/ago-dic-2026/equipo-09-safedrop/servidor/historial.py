# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Gestionar el historial y la visita activa.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Contexto local V4.3. No contiene tokens QR ni controla actuadores."""
import json
import os
import re
import time
from pathlib import Path

RUN = r'[0-9]{8}T[0-9]{6}_[0-9a-f]{6}'
VID = r'[0-9a-f]{10}'
BASE = Path.home() / 'SafeDrop_privado'
# Una asociacion expresa coincidencia durante la visita, no identidad
# del visitante, autorizacion de deposito ni confirmacion de cierre.
def valido(patron, valor):
    return isinstance(valor, str) and re.fullmatch(patron, valor) is not None

def ruta_contexto(sesion, base=BASE):
    if not valido(RUN, sesion):
        raise ValueError('Sesion invalida')
    return base / 'contexto_v43' / (sesion + '.json')

def escribir_contexto(sesion, visita, inicio, fin, base=BASE):
    if not valido(VID, visita) or not 0 <= inicio <= fin <= inicio+100:
        raise ValueError('Contexto invalido')
    ruta = ruta_contexto(sesion, base)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps({'visita': visita, 'inicio': inicio, 'fin': fin}), encoding='utf-8')
    tmp.replace(ruta)

def limpiar_contexto(sesion, base=BASE):
    if sesion:
        ruta_contexto(sesion, base).unlink(missing_ok=True)

def visita_activa(sesion, ahora=None, base=BASE):
    if not valido(RUN, sesion):
        return None
    ahora = time.monotonic() if ahora is None else ahora
    try:
        ruta = ruta_contexto(sesion, base)
        if ruta.is_symlink() or ruta.stat().st_size > 1024:
            return None
        d = json.loads(ruta.read_text(encoding='utf-8'))
        i, f, v = d['inicio'], d['fin'], d['visita']
        if (type(i) not in (float,int) or type(f) not in (float,int)
                or not 0 <= i <= ahora < f <= i+100 or not valido(VID,v)):
            return None
        return sesion + '_' + v
    except (OSError, ValueError, KeyError, TypeError):
        return None

def guardar_autorizacion(sesion, visita, intento, jpg, base=BASE):
    """Solo JPEG de autorizacion ya consumida; nunca en la carpeta Firebase."""
    if (not valido(RUN,sesion) or not valido(VID,visita)
            or type(intento) is not int or not 1 <= intento <= 5
            or not isinstance(jpg,bytes) or not 0 < len(jpg) <= 200*1024
            or not jpg.startswith(b'\xff\xd8') or not jpg.endswith(b'\xff\xd9')):
        raise ValueError('Evidencia local invalida')
    carpeta = base / 'evidencias_qr_local' / sesion
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / (visita + '_%02d.jpg' % intento)
    # No sobreescribir una evidencia previa.
    with ruta.open('xb') as f:
        f.write(jpg)
    return ruta
