# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Preparar la clave local del seguro.
# Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026

"""Genera clave de prueba una vez. Nunca subir ni enviar el valor."""
import secrets
from control_servo import CLAVE, cargar_clave

CLAVE.parent.mkdir(parents=True, exist_ok=True)
try:
    with CLAVE.open('x', encoding='ascii') as f:
        f.write(secrets.token_hex(32))
except FileExistsError:
    pass
clave = cargar_clave().hex()
print('Copia SOLO en config.py privado de la ESP32 de control:')
print('SERVO_KEY_HEX = "' + clave + '"')
print('No compartir esta salida ni guardar el config.py en Git.')
