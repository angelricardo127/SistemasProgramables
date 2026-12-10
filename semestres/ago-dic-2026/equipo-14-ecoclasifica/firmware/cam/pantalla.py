# ============================================
# Proyecto:  EcoClasifica
# Archivo:   cam/pantalla.py
# Objetivo:  LCD I2C 1.3" (SH1106 128x64): texto con salto de línea automático y sin acentos.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

from machine import Pin, SoftI2C
import config
import sh1106

_ACENTOS = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n",
            "Á": "A", "É": "E", "Í": "I", "Ó": "O", "Ú": "U", "Ñ": "N",
            "¿": "", "¡": ""}


class Pantalla:
    def __init__(self):
        self.ok = False
        try:
            i2c = SoftI2C(scl=Pin(config.PIN_SCL), sda=Pin(config.PIN_SDA), freq=400000)
            dirs = i2c.scan()
            print("I2C dispositivos:", [hex(d) for d in dirs])
            addr = 0x3C if 0x3C in dirs else (0x3D if 0x3D in dirs else None)
            if addr is None:
                print("LCD: no se detectó (revisa SDA/SCL/VCC/GND)")
                return
            self._oled = sh1106.SH1106_I2C(128, 64, i2c, None, addr)
            self.ok = True
        except Exception as e:
            print("LCD: error al iniciar:", e)

    def mostrar(self, texto):
        print("LCD:", texto)
        if not self.ok:
            return
        for k, v in _ACENTOS.items():
            texto = texto.replace(k, v)
        lineas, actual = [], ""
        for palabra in texto.split():
            prueba = palabra if not actual else actual + " " + palabra
            if len(prueba) <= 16:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra[:16]
        if actual:
            lineas.append(actual)
        lineas = lineas[:6]
        y0 = (64 - len(lineas) * 10) // 2
        try:
            self._oled.fill(0)
            for i, l in enumerate(lineas):
                self._oled.text(l, (128 - len(l) * 8) // 2, y0 + i * 10, 1)
            self._oled.show()
        except Exception as e:
            print("LCD: error al escribir:", e)
