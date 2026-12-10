# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Autenticar órdenes del seguro y verificar la vigencia del depósito.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Protocolo de actuacion local V5.0, compatible con MicroPython y CPython."""
import hashlib
import os
import binascii

def firma(clave, mensaje):
    # HMAC-SHA256, clave exactamente de 32 bytes.
    if len(clave) != 32:
        raise ValueError('Clave invalida')
    k = clave + b'\x00' * 32
    ipad = bytearray(64)
    opad = bytearray(64)
    for i in range(64):
        ipad[i] = k[i] ^ 0x36
        opad[i] = k[i] ^ 0x5c
    interior = hashlib.sha256(bytes(ipad) + mensaje).digest()
    return binascii.hexlify(hashlib.sha256(bytes(opad) + interior).digest())

def iguales(a,b):
    if len(a) != len(b):
        return False
    dif = 0
    for x,y in zip(a,b):
        dif |= x ^ y
    return dif == 0

def hex_valido(valor,n):
    return len(valor) == n and all(x in b'0123456789abcdef' for x in valor)

class Reto:
    def __init__(self, clave, aleatorio=os.urandom):
        if len(clave) != 32:
            raise ValueError('Clave invalida')
        self.clave = clave
        self.aleatorio = aleatorio
        self.nonce = None
        self.inicio = None

    def emitir(self, ahora):
        self.nonce = binascii.hexlify(self.aleatorio(16))
        self.inicio = ahora
        return self.nonce

    def invalidar(self):
        self.nonce = None
        self.inicio = None

    def aceptar(self, datos, ahora, diferencia):
        # ABRIR|nonce|id_visita (33 bytes)|firma; reto de un solo uso.
        if len(datos) > 180 or self.nonce is None:
            return None
        partes = datos.split(b'|')
        if len(partes) != 4:
            return None
        orden, nonce, visita, mac = partes
        if orden not in (b'ABRIR',b'CERRAR') or nonce != self.nonce:
            return None
        if not 0 <= diferencia(ahora,self.inicio) <= 8000:
            self.invalidar()
            return None
        if (len(visita) != 33 or visita[8:9] != b'T' or visita[15:16] != b'_'
                or visita[22:23] != b'_' or not hex_valido(visita[:8],8)
                or not hex_valido(visita[9:15],6) or not hex_valido(visita[16:22],6)
                or not hex_valido(visita[23:],10)):
            # Identificador real: 15 + 1 + 6 + 1 + 10 = 33 caracteres.
            return None
        if not iguales(firma(self.clave,b'|'.join(partes[:3])),mac):
            return None
        self.invalidar()
        return orden,nonce,visita


def deposito_vigente(base, candidato, peso, edad_ms, minimo=20.0, tolerancia=5.0, max_edad_ms=6000):
    """Una lectura valida y reciente debe mantener el incremento confirmado.
    No verifica posicion de puerta ni ausencia de manos."""
    if any(type(v) not in (int,float) for v in (base,candidato,peso,edad_ms)):
        return False
    return (-15 <= base <= 5000 and -15 <= candidato <= 5000
            and -15 <= peso <= 5000 and 0 <= edad_ms <= max_edad_ms
            and peso-base >= minimo and abs(peso-candidato) <= tolerancia)
