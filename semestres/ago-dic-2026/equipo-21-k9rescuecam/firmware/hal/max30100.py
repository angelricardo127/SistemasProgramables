# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: max30100.py
# Objetivo: Driver I2C en MicroPython para configurar y leer muestras IR y RED del sensor MAX30100
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================

import time

# Direccion y registros principales del MAX30100
MAX30100_ADDR = 0x57

REG_INT_STATUS = 0x00
REG_INT_ENABLE = 0x01
REG_FIFO_WR_PTR = 0x02
REG_OVF_COUNTER = 0x03
REG_FIFO_RD_PTR = 0x04
REG_FIFO_DATA = 0x05
REG_MODE_CONFIG = 0x06
REG_SPO2_CONFIG = 0x07
REG_LED_CONFIG = 0x09
REG_PART_ID = 0xFF

MODE_HR_ONLY = 0x02
MODE_SPO2_HR = 0x03


class MAX30100:
    def __init__(self, i2c, addr=MAX30100_ADDR):
        self.i2c = i2c
        self.addr = addr
        self._init_sensor()

    def _write_reg(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes([val]))

    def _read_reg(self, reg, nbytes=1):
        return self.i2c.readfrom_mem(self.addr, reg, nbytes)

    def _init_sensor(self):
        # Reset suave del sensor
        self._write_reg(REG_MODE_CONFIG, 0x40)
        time.sleep_ms(50)

        # Limpiar punteros FIFO
        self._write_reg(REG_FIFO_WR_PTR, 0x00)
        self._write_reg(REG_OVF_COUNTER, 0x00)
        self._write_reg(REG_FIFO_RD_PTR, 0x00)

        # Habilitar interrupcion de FIFO listo / datos
        self._write_reg(REG_INT_ENABLE, 0x10)

        # Configurar SpO2 + HR (100Hz por defecto)
        self._write_reg(REG_SPO2_CONFIG, 0x47)

        # Corriente de LEDs RED e IR (~24mA)
        self._write_reg(REG_LED_CONFIG, 0x77)

        # Activar modo SpO2 + HR
        self._write_reg(REG_MODE_CONFIG, MODE_SPO2_HR)

    def read_fifo(self):
        # Lee una muestra de 4 bytes: [IR_MSB, IR_LSB, RED_MSB, RED_LSB]
        data = self._read_reg(REG_FIFO_DATA, 4)
        ir = (data[0] << 8) | data[1]
        red = (data[2] << 8) | data[3]
        return ir, red
