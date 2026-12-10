# ============================================
# Proyecto:  Mano Robotica LSM
# Archivo:   hal.py
# Objetivo: capa de Abstracción de Hardware: encapsula los pines GPIO, 
# los sensores PIR/DHT11 y el control suavizado PWM de los 5 servomotores.
# Equipo:    Mayra Nayelli González Hernández 23240399
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# HAL (Hardware Abstraction Layer) 
# Pines Servos: Pulgar (13), Índice (26), Medio (27), Anular (14), Meñique (12)
# Pines Sensores: PIR Out (5) | DHT11 Data (4)
# =============================================================================

import machine

try:
    import dht
except ImportError:
    dht = None

PINES_SERVOS = [13, 26, 27, 14, 12]
LIMITES_SERVOS = [
    (0.0, 60.0),    # Pulgar: tope máximo de seguridad 60°
    (0.0, 180.0),   # Índice
    (0.0, 180.0),   # Medio
    (0.0, 180.0),   # Anular
    (0.0, 180.0)    # Meñique
]

class ServoSmooth:
    def __init__(self, pin, min_angle=0.0, max_angle=180.0, min_us=500, max_us=2500):
        self.pwm = machine.PWM(machine.Pin(pin), freq=50)
        self.min_angle = min_angle
        self.max_angle = max_angle
        self.min_us = min_us
        self.max_us = max_us
        pos_ini = (min_angle + max_angle) / 2.0
        self.pos_actual = pos_ini
        self.pos_destino = pos_ini
        self.write_angle(pos_ini)

    def write_angle(self, angle):
        angle = max(self.min_angle, min(self.max_angle, angle))
        us = self.min_us + (angle / 180.0) * (self.max_us - self.min_us)
        duty = int((us / 20000.0) * 1023)
        self.pwm.duty(duty)

    def set_target(self, angle):
        self.pos_destino = max(self.min_angle, min(self.max_angle, angle))

    def update(self, speed=0.25):
        if abs(self.pos_actual - self.pos_destino) > 1.0:
            self.pos_actual += (self.pos_destino - self.pos_actual) * speed
            self.write_angle(self.pos_actual)
            return True
        else:
            self.pos_actual = self.pos_destino
            self.write_angle(self.pos_actual)
            return False


class HardwareMano:
    def __init__(self):
        self.servos = [
            ServoSmooth(PINES_SERVOS[i], LIMITES_SERVOS[i][0], LIMITES_SERVOS[i][1])
            for i in range(5)
        ]
        self.pin_pir = machine.Pin(5, machine.Pin.IN, machine.Pin.PULL_DOWN)
        self.sensor_dht = dht.DHT11(machine.Pin(4)) if dht else None

    def mover_dedos(self, angulos):
        for i in range(5):
            self.servos[i].set_target(angulos[i])

    def actualizar_servos(self):
        moviendo = False
        for s in self.servos:
            if s.update():
                moviendo = True
        return moviendo

    def obtener_angulos_destino(self):
        return [int(s.pos_destino) for s in self.servos]

    def leer_pir(self):
        return self.pin_pir.value() == 1

    def leer_dht(self):
        if not self.sensor_dht:
            return None, None
        try:
            self.sensor_dht.measure()
            return self.sensor_dht.temperature(), self.sensor_dht.humidity()
        except OSError:
            return None, None
