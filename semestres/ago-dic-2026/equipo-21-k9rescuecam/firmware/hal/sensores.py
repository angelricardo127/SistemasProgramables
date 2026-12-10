# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: sensores.py
# Objetivo: Realiza las operaciones de los sensores
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================
import time
import dht
from machine import Pin, I2C, UART
from hal.max30100 import MAX30100


class GestorSensores:
    def __init__(self):
        # DHT11 en GPIO 32
        self.sensor_dht = dht.DHT11(Pin(32))
        self.temp_val = 0
        self.hum_val = 0
        self.ultimo_dht_ms = 0

        # MPU6050 en I2C(0): SDA=14, SCL=15
        self.i2c_mpu = I2C(0, scl=Pin(15), sda=Pin(14), freq=400000)
        self.mpu_addr = 0x68
        try:
            self.i2c_mpu.writeto_mem(self.mpu_addr, 0x6B, bytes([0]))
        except Exception:
            pass

        # MAX30100 en I2C(1): SDA=21, SCL=22
        try:
            i2c_max = I2C(1, scl=Pin(22), sda=Pin(21), freq=100000)
            self.sensor_max = MAX30100(i2c_max)
        except Exception as e:
            print("Error init MAX30100:", e)
            self.sensor_max = None

        # GPS NEO-6M en UART(2): GPS TX -> GPIO 18 (rx=18), GPS RX -> GPIO 19 (tx=19)
        self.gps_uart = UART(2, baudrate=9600, tx=19, rx=18, rxbuf=2048)
        self.gps_buffer = ""
        self.lat_val = 0.0
        self.lon_val = 0.0
        self.sats_val = 0

        # Variables de pulso (BPM y SpO2)
        self.ir_crudo = 0
        self.red_crudo = 0
        self.dc_ir = 0.0
        self.dc_red = 0.0
        self.amp_ir = 40.0
        self.ac_ir_anterior = 0.0
        self.min_ir_ciclo = 0.0
        self.max_ir_ciclo = 0.0
        self.min_red_ciclo = 0.0
        self.max_red_ciclo = 0.0
        self.ultimo_latido_ms = 0
        self.historial_bpm = []
        self.bpm_actual = 0
        self.spo2_actual = 0
        self.sin_dedo_contador = 0

    def leer_dht(self):
        ahora_ms = time.ticks_ms()
        if self.ultimo_dht_ms != 0 and time.ticks_diff(ahora_ms, self.ultimo_dht_ms) < 2500:
            return self.temp_val, self.hum_val
        try:
            self.ultimo_dht_ms = ahora_ms
            self.sensor_dht.measure()
            self.temp_val = self.sensor_dht.temperature()
            self.hum_val = self.sensor_dht.humidity()
        except Exception:
            pass
        return self.temp_val, self.hum_val

    def leer_mpu(self):
        try:
            data = self.i2c_mpu.readfrom_mem(self.mpu_addr, 0x3B, 6)

            def to_int(msb, lsb):
                val = (msb << 8) | lsb
                return val - 65536 if val > 32767 else val

            ax = round(to_int(data[0], data[1]) / 16384.0, 2)
            ay = round(to_int(data[2], data[3]) / 16384.0, 2)
            az = round(to_int(data[4], data[5]) / 16384.0, 2)
            return ax, ay, az
        except Exception:
            return 0.0, 0.0, 0.0

    def _reiniciar_pulso(self):
        self.dc_ir = 0.0
        self.dc_red = 0.0
        self.amp_ir = 40.0
        self.ac_ir_anterior = 0.0
        self.min_ir_ciclo = 0.0
        self.max_ir_ciclo = 0.0
        self.min_red_ciclo = 0.0
        self.max_red_ciclo = 0.0
        self.ultimo_latido_ms = 0
        self.historial_bpm = []
        self.bpm_actual = 0
        self.spo2_actual = 0
        self.sin_dedo_contador = 0

    def actualizar_pulso(self):
        if self.sensor_max is None:
            self._reiniciar_pulso()
            return

        try:
            ir, red = self.sensor_max.read_fifo()
            self.ir_crudo = ir
            self.red_crudo = red
        except Exception:
            return

        if ir < 15000 or red < 5000:
            self.sin_dedo_contador += 1
            if self.sin_dedo_contador >= 3:
                self._reiniciar_pulso()
            return

        self.sin_dedo_contador = 0

        if self.dc_ir == 0.0:
            self.dc_ir = float(ir)
            self.dc_red = float(red)
            return

        self.dc_ir = 0.92 * self.dc_ir + 0.08 * ir
        self.dc_red = 0.92 * self.dc_red + 0.08 * red

        ac_ir = ir - self.dc_ir
        ac_red = red - self.dc_red
        self.amp_ir = max(25.0, self.amp_ir * 0.992, abs(ac_ir))

        self.min_ir_ciclo = min(self.min_ir_ciclo, ac_ir)
        self.max_ir_ciclo = max(self.max_ir_ciclo, ac_ir)
        self.min_red_ciclo = min(self.min_red_ciclo, ac_red)
        self.max_red_ciclo = max(self.max_red_ciclo, ac_red)

        ahora_ms = time.ticks_ms()
        umbral_disparo = 0.45 * self.amp_ir

        if self.ac_ir_anterior <= umbral_disparo and ac_ir > umbral_disparo:
            if self.ultimo_latido_ms != 0:
                delta_ms = time.ticks_diff(ahora_ms, self.ultimo_latido_ms)
                if 300 <= delta_ms <= 1500:
                    bpm_inst = 60000.0 / delta_ms
                    self.historial_bpm.append(bpm_inst)
                    if len(self.historial_bpm) > 4:
                        self.historial_bpm.pop(0)
                    self.bpm_actual = int(
                        round(sum(self.historial_bpm) / len(self.historial_bpm))
                    )

                    pp_ir = self.max_ir_ciclo - self.min_ir_ciclo
                    pp_red = self.max_red_ciclo - self.min_red_ciclo
                    if pp_ir > 10 and pp_red > 5 and self.dc_ir > 0 and self.dc_red > 0:
                        ratio_r = (pp_red / self.dc_red) / (pp_ir / self.dc_ir)
                        if 0.2 <= ratio_r <= 1.2:
                            spo2_calc = max(90, min(100, int(round(110.0 - 25.0 * ratio_r))))
                            self.spo2_actual = (
                                spo2_calc
                                if self.spo2_actual == 0
                                else int(round(0.7 * self.spo2_actual + 0.3 * spo2_calc))
                            )

            self.ultimo_latido_ms = ahora_ms
            self.min_ir_ciclo = 0.0
            self.max_ir_ciclo = 0.0
            self.min_red_ciclo = 0.0
            self.max_red_ciclo = 0.0

        if self.ultimo_latido_ms != 0 and time.ticks_diff(ahora_ms, self.ultimo_latido_ms) > 3000:
            self.ultimo_latido_ms = 0
            self.historial_bpm = []

        self.ac_ir_anterior = ac_ir

    def _nmea_a_decimal(self, valor_raw, hemisferio):
        val = float(valor_raw)
        grados = int(val / 100)
        minutos = val % 100
        decimal = grados + (minutos / 60.0)
        if hemisferio in ("S", "W"):
            decimal = -decimal
        return round(decimal, 6)

    def leer_gps(self):
        try:
            disponibles = self.gps_uart.any()
            if not disponibles:
                return
            bloque = self.gps_uart.read(disponibles)
            if not bloque:
                return

            self.gps_buffer += bloque.decode("utf-8", "ignore")
            if len(self.gps_buffer) > 2048:
                self.gps_buffer = self.gps_buffer[-1024:]

            while "\n" in self.gps_buffer:
                linea, self.gps_buffer = self.gps_buffer.split("\n", 1)
                line_str = linea.strip()

                if line_str.startswith(("$GPGGA", "$GNGGA")):
                    parts = line_str.split(",")
                    fix = parts[6] if len(parts) > 6 else "0"
                    if len(parts) > 7 and parts[7]:
                        try:
                            self.sats_val = int(parts[7])
                        except Exception:
                            pass
                    if len(parts) > 6 and parts[2] and parts[4] and fix != "0":
                        self.lat_val = self._nmea_a_decimal(parts[2], parts[3])
                        self.lon_val = self._nmea_a_decimal(parts[4], parts[5])

                elif line_str.startswith(("$GPRMC", "$GNRMC")):
                    parts = line_str.split(",")
                    estado = parts[2] if len(parts) > 2 else "V"
                    if estado == "A" and len(parts) > 6 and parts[3] and parts[5]:
                        self.lat_val = self._nmea_a_decimal(parts[3], parts[4])
                        self.lon_val = self._nmea_a_decimal(parts[5], parts[6])
        except Exception:
            pass

    def construir_json(self, estado_buzzer):
        t, h = self.leer_dht()
        ax, ay, az = self.leer_mpu()
        return (
            f'{{"temp":{t},"hum":{h},"ax":{ax},"ay":{ay},"az":{az},'
            f'"bpm":{self.bpm_actual},"spo2":{self.spo2_actual},'
            f'"ir":{self.ir_crudo},"red":{self.red_crudo},'
            f'"buzzer":{1 if estado_buzzer else 0},'
            f'"lat":{self.lat_val},"lon":{self.lon_val},"satellites":{self.sats_val}}}'
        )