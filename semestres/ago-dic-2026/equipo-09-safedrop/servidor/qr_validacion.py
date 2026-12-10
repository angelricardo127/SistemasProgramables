# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Validar pases QR.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Autorizaciones V4.2: vigencia y consumo atomico, sin actuacion.
Base separada de V3 y V4.1; nunca usar estos pases para una entrega real.
No contiene MQTT. Solo se persiste el hash de cada codigo."""
import hashlib
import re
import secrets
import time
from contextlib import closing
from pathlib import Path
from qr_autorizacion_http import conectar_bd, validar_y_consumir

DB_V42 = Path(__file__).resolve().parent / 'qr_autorizados_v42.sqlite3'
PREFIJO = 'SD-V42-'
RESULTADOS_V42 = frozenset(('NO_EVALUADO', 'SIN_QR', 'MULTIPLES_QR',
    'FORMATO_INVALIDO', 'DESCONOCIDO', 'CADUCADO', 'YA_UTILIZADO',
    'AUTORIZADO_V42_SIN_APERTURA', 'VISITA_YA_AUTORIZADA', 'ERROR_VALIDACION'))

def huella(codigo):
    return 'SD-' + hashlib.sha256(codigo.encode('ascii')).hexdigest()

def crear_pase_v42(minutos=30, db_path=DB_V42, ahora=None):
    if type(minutos) is not int or not 1 <= minutos <= 60:
        raise ValueError('Vigencia invalida')
    actual = int(time.time() if ahora is None else ahora)
    codigo = PREFIJO + secrets.token_urlsafe(20)
    vence = actual + minutos * 60
    with closing(conectar_bd(db_path)) as bd:
        with bd:
            bd.execute('INSERT INTO pases(codigo, vence) VALUES (?, ?)',
                       (huella(codigo), vence))
    return codigo, vence

def evaluar_v42(codigos, autorizada=False, db_path=DB_V42, ahora=None):
    if not codigos:
        return 'SIN_QR'
    if autorizada:
        return 'VISITA_YA_AUTORIZADA'
    if any(not isinstance(c, str) for c in codigos):
        return 'FORMATO_INVALIDO'
    distintos = set(codigos)
    if len(distintos) != 1:
        return 'MULTIPLES_QR'
    codigo = next(iter(distintos))
    if re.fullmatch(r'SD-V42-[A-Za-z0-9_-]{27}', codigo) is None:
        return 'FORMATO_INVALIDO'
    ok, motivo = validar_y_consumir(huella(codigo), db_path=db_path, ahora=ahora)
    return 'AUTORIZADO_V42_SIN_APERTURA' if ok else motivo
