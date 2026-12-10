# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Gestionar la autorización y consumo de pases QR.
# Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026

"""Autorizaciones V5.0: vigencia y consumo atomico, autorizacion separada de actuacion.
Base privada separada; solo demostraciones supervisadas.
No contiene MQTT. Solo se persiste el hash de cada codigo."""
import hashlib
import re
import secrets
import time
from contextlib import closing
from pathlib import Path
from qr_autorizacion_http import conectar_bd, validar_y_consumir

DB_V50 = Path.home() / 'SafeDrop_privado' / 'qr_autorizados_v50.sqlite3'
PREFIJO = 'SD-V50-'
RESULTADOS_V50 = frozenset(('NO_EVALUADO', 'SIN_QR', 'MULTIPLES_QR',
    'FORMATO_INVALIDO', 'DESCONOCIDO', 'CADUCADO', 'YA_UTILIZADO',
    'AUTORIZADO_V50', 'VISITA_YA_AUTORIZADA', 'ERROR_VALIDACION'))

def huella(codigo):
    return 'SD-' + hashlib.sha256(codigo.encode('ascii')).hexdigest()

def crear_pase_v50(minutos=30, db_path=DB_V50, ahora=None):
    if type(minutos) is not int or not 1 <= minutos <= 60:
        raise ValueError('Vigencia invalida')
    actual = int(time.time() if ahora is None else ahora)
    codigo = PREFIJO + secrets.token_urlsafe(20)
    vence = actual + minutos * 60
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(conectar_bd(db_path)) as bd:
        with bd:
            bd.execute('INSERT INTO pases(codigo, vence) VALUES (?, ?)',
                       (huella(codigo), vence))
    return codigo, vence

def evaluar_v50(codigos, autorizada=False, db_path=DB_V50, ahora=None):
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
    if re.fullmatch(r'SD-V50-[A-Za-z0-9_-]{27}', codigo) is None:
        return 'FORMATO_INVALIDO'
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    ok, motivo = validar_y_consumir(huella(codigo), db_path=db_path, ahora=ahora)
    return 'AUTORIZADO_V50' if ok else motivo
