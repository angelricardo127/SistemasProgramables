# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Gestionar pases QR de ensayo.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA V4
# Archivo: qr_ensayo.py
# Objetivo: Validar pases de ensayo sin enviar ordenes MQTT.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
import secrets
import time
from contextlib import closing
from pathlib import Path
from qr_autorizacion_http import conectar_bd, validar_y_consumir

DB_ENSAYO = Path(__file__).resolve().parent / 'qr_autorizados_v4_ensayo.sqlite3'
PREFIJO = 'SD-ENSAYO-'
RESULTADOS = frozenset(('NO_EVALUADO', 'SIN_QR', 'MULTIPLES_QR',
                       'NO_ES_PASE_ENSAYO', 'DESCONOCIDO', 'CADUCADO',
                       'YA_UTILIZADO', 'AUTORIZADO_ENSAYO',
                       'VISITA_YA_AUTORIZADA', 'ERROR_VALIDACION'))

def crear_pase_ensayo(minutos=30, db_path=DB_ENSAYO, ahora=None):
    if not isinstance(minutos, int) or not 1 <= minutos <= 60:
        raise ValueError('Vigencia invalida')
    actual = int(time.time() if ahora is None else ahora)
    codigo = PREFIJO + secrets.token_urlsafe(20)
    vence = actual + minutos * 60
    with closing(conectar_bd(db_path)) as bd:
        with bd:
            bd.execute('INSERT INTO pases(codigo, vence) VALUES (?, ?)', (codigo, vence))
    return codigo, vence

def evaluar_qr(codigos, autorizada=False, db_path=DB_ENSAYO, ahora=None):
    # No imprimir, almacenar ni devolver los valores de los QR.
    if not codigos:
        return 'SIN_QR'
    if autorizada:
        return 'VISITA_YA_AUTORIZADA'
    distintos = set(codigos)
    if len(distintos) != 1:
        return 'MULTIPLES_QR'
    codigo = next(iter(distintos))
    if not isinstance(codigo, str) or not codigo.startswith(PREFIJO) or len(codigo) > 100:
        return 'NO_ES_PASE_ENSAYO'
    ok, motivo = validar_y_consumir(codigo, db_path=db_path, ahora=ahora)
    return 'AUTORIZADO_ENSAYO' if ok else motivo
