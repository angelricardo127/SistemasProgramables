# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Enviar órdenes autenticadas al servomotor.
# Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026

"""PC: una orden autenticada por autorizacion. No reintentar aperturas."""
import hashlib
import hmac
import queue
import re
import time
from pathlib import Path

CLAVE = Path.home() / 'SafeDrop_privado' / 'servo_v50.key'
SOLICITUD = 'safedrop/v5/seguro/reto/solicitud'
RESPUESTA = 'safedrop/v5/seguro/reto/respuesta'
CMD = 'safedrop/v5/seguro/cmd'
ACK = 'safedrop/v5/seguro/ack'
ESTADOS = frozenset(('APERTURA_ORDENADA','CIERRE_ORDENADO','SIN_REFERENCIA','OCUPADA',
                     'RECHAZADA','SIN_RESPUESTA','ERROR_MQTT','NO_SOLICITADA'))

def cargar_clave(ruta=CLAVE):
    texto = ruta.read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{64}',texto):
        raise ValueError('Clave privada V5 invalida')
    return bytes.fromhex(texto)

def firma(clave, datos):
    return hmac.new(clave,datos,hashlib.sha256).hexdigest().encode('ascii')

def validar_ack(clave, mensaje, nonce, visita):
    partes = mensaje.split(b'|')
    if len(partes)!=5 or partes[:3]!=[b'ACK',nonce,visita]:
        return None
    if not hmac.compare_digest(firma(clave,b'|'.join(partes[:4])),partes[4]):
        return None
    try:
        estado = partes[3].decode('ascii')
    except UnicodeError:
        return None
    return estado if estado in ESTADOS else None

def solicitar(cliente, respuestas, clave, visita, orden='ABRIR'):
    """El cliente debe tener suscritos RESPUESTA y ACK y loop activo."""
    if not re.fullmatch(r'[0-9]{8}T[0-9]{6}_[0-9a-f]{6}_[0-9a-f]{10}',visita):
        raise ValueError('Visita invalida')
    if orden not in ('ABRIR','CERRAR'):
        raise ValueError('Orden invalida')
    if not cliente.is_connected():
        return 'ERROR_MQTT'
    while True:
        try:
            respuestas.get_nowait()
        except queue.Empty:
            break
    if cliente.publish(SOLICITUD,b'RETO',qos=0,retain=False).rc != 0:
        return 'ERROR_MQTT'
    limite = time.monotonic()+5
    nonce = None
    while time.monotonic()<limite:
        try:
            topico, datos = respuestas.get(timeout=max(.01,limite-time.monotonic()))
        except queue.Empty:
            break
        if topico==RESPUESTA and re.fullmatch(rb'[0-9a-f]{32}',datos):
            nonce=datos
            break
    if nonce is None:
        return 'SIN_RESPUESTA'
    vid=visita.encode('ascii')
    cuerpo=orden.encode('ascii')+b'|'+nonce+b'|'+vid
    if cliente.publish(CMD,cuerpo+b'|'+firma(clave,cuerpo),qos=0,retain=False).rc != 0:
        return 'ERROR_MQTT'
    limite=time.monotonic()+5
    while time.monotonic()<limite:
        try:
            topico, datos=respuestas.get(timeout=max(.01,limite-time.monotonic()))
        except queue.Empty:
            break
        if topico==ACK:
            estado=validar_ack(clave,datos,nonce,vid)
            if estado:
                return estado
    return 'SIN_RESPUESTA'
