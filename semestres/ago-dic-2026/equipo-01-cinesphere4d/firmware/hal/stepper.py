# ============================================
# Proyecto:  cineSphere4D
# Archivo:   hal/stepper.py
# Objetivo:  Mover los ventiladores izq→der / der→izq con el paso a paso 28BYJ-48 y el ULN2003
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
import time

import micropython

from machine import Pin, mem32

GPIO_OUT_W1TS = 0x3FF44008     # ESP32: poner en 1 los bits indicados del puerto GPIO0-31
GPIO_OUT_W1TC = 0x3FF4400C     # ESP32: poner en 0 los bits indicados

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

import config

# Secuencia de medio paso (8 fases): más suave, 4096 pasos por vuelta del 28BYJ-48
HALF_STEP = (
    (1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0),
    (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1),
)
# Secuencia de paso completo con dos bobinas (4 fases): el doble de recorrido por paso y más fuerza,
# 2048 pasos por vuelta
FULL_STEP = ((1, 1, 0, 0), (0, 1, 1, 0), (0, 0, 1, 1), (1, 0, 0, 1))

BURST_MS = 20       # máximo de pasos seguidos antes de ceder el turno al Bluetooth y al resto
SLEEP_US = 3000     # si falta más que esto para el siguiente paso se cede el turno en vez de esperar
STEP_OVERHEAD_US = 220  # tiempo que se come cada paso en MicroPython (medido); se descuenta para terminar a tiempo


class Stepper:
    """Gira los ventiladores STEPPER_BLOCK_DEG grados por bloque, en lo que dura el bloque.

    Cada bloque "Mover ventilador" ('LTR' o 'RTL') fija un destino: la posición actual más
    STEPPER_BLOCK_DEG en su dirección, recortado al recorrido 0…STEPPER_RANGE_DEG (0 = punta izquierda, donde se estaciona;
    STEPPER_RANGE_DEG = punta derecha). La velocidad se recalcula en cada paso con los pasos que faltan y el
    tiempo que le queda al bloque: un bloque corto gira más rápido y uno largo más lento, sin bajar
    nunca de STEPPER_STEP_MS por paso (velocidad máxima).
    """

    def __init__(self):
        """Configura las 4 bobinas, la secuencia de pasos, los topes y la rampa según config.py."""
        self.coils = [Pin(p, Pin.OUT, value=0) for p in config.STEPPER_PINS]
        self.sequence = FULL_STEP if config.STEPPER_FULL_STEP else HALF_STEP
        self.nphases = len(self.sequence)
        # Máscaras de bits por fase para escribir las 4 bobinas en una sola operación (pines < 32)
        self.masks = None
        if all(p < 32 for p in config.STEPPER_PINS):
            all_mask = 0
            for p in config.STEPPER_PINS:
                all_mask |= 1 << p
            self.masks = []
            for levels in self.sequence:
                on = 0
                for p, lv in zip(config.STEPPER_PINS, levels):
                    if lv:
                        on |= 1 << p
                self.masks.append((on, all_mask & ~on))
        self.per_rev = 2048 if config.STEPPER_FULL_STEP else 4096
        self.direction = None   # dirección del bloque en curso
        self.key = None         # identifica el bloque en curso (dos bloques seguidos iguales son distintos)
        self.deadline = 0       # ticks_ms en que termina el bloque en curso
        self.target = 0         # paso destino del bloque en curso
        self.finish_dir = None  # bloque terminado sin llegar a su destino: sigue a velocidad máxima
        self.phase = 0
        self.steps = 0          # contador de pasos (positivo = izq→der), 0 = punta izquierda
        self.min_us = max(400, int(config.STEPPER_STEP_MS * 1000))
        self.start_us = max(self.min_us, int(getattr(config, "STEPPER_START_MS", 3) * 1000))
        self.ramp_steps = max(1, int(getattr(config, "STEPPER_RAMP_STEPS", 150)))
        self._run = 0           # pasos seguidos en la misma dirección (para la rampa de arranque)
        self._run_dir = None
        self.block_steps = int(config.STEPPER_BLOCK_DEG * self.per_rev / 360)
        self.limit_right = int(config.STEPPER_RANGE_DEG * self.per_rev / 360)     # punta derecha
        self.limit_left = 0                                                       # punta izquierda (estacionado)
        self._t_start = 0
        self._s_start = 0
        self.homing = False     # estacionándose en la punta izquierda tras detener o terminar la secuencia

    def set_motion(self, direction, remaining_s=0.0, key=None, travel_deg=None):
        """Llamado cada CONTROL_PERIOD_MS: dirección del bloque activo, segundos que le quedan y su id.

        travel_deg = grados que gira el bloque en su dirección (0-1200, los elige el usuario en la
        interfaz). Sin ellos el bloque gira STEPPER_BLOCK_DEG. Siempre se respetan los topes.
        """
        if direction not in ("LTR", "RTL"):
            if self.direction is not None:
                if config.STEPPER_FINISH_SWEEP and self.can_move(self.direction):
                    self.finish_dir = self.direction     # el bloque acabó: termina sus grados
                else:
                    self._report("fin del bloque")
            self.direction = None
            self.key = None
            return
        if direction != self.direction or key != self.key:     # empieza un bloque nuevo
            self.key = key
            self.finish_dir = None
            self.homing = False
            n = self.block_steps
            if travel_deg is not None:
                n = int(max(0.0, travel_deg) * self.per_rev / 360)
            if direction == "LTR":
                self.target = min(self.limit_right, self.steps + n)
            else:
                self.target = max(self.limit_left, self.steps - n)
            self._t_start = time.ticks_ms()
            self._s_start = self.steps
            if getattr(config, "STEPPER_DEBUG", False):
                print("MOTOR %s: %d° en %.1f s (de %d° a %d°)" % (
                    direction, abs(self.target - self.steps) * 360 // self.per_rev, remaining_s,
                    self.degrees(), round(self.target * 360 / self.per_rev)))
        self.direction = direction
        self.deadline = time.ticks_add(time.ticks_ms(), int(max(0.0, remaining_s) * 1000))

    def _report(self, why):
        """Con STEPPER_DEBUG imprime cuánto giró el motor y en cuánto tiempo."""
        if getattr(config, "STEPPER_DEBUG", False):
            print("MOTOR %s: giró %d° en %d ms, posición %d°" % (
                why, abs(self.steps - self._s_start) * 360 // self.per_rev,
                time.ticks_diff(time.ticks_ms(), self._t_start), self.degrees()))

    def set_direction(self, direction):
        """Compatibilidad: mover sin duración = velocidad máxima."""
        self.set_motion(direction, 0.0)

    def stop(self):
        """Detiene el motor al instante (también cancela el recorrido pendiente)."""
        self.direction = None
        self.key = None
        self.finish_dir = None
        self.homing = False
        self._release()

    def home(self):
        """Se estaciona en la punta izquierda (0°) a velocidad máxima, sin ventiladores."""
        self.stop()
        if self.steps == 0:
            return
        self.target = 0
        self.finish_dir = "RTL" if self.steps > 0 else "LTR"
        self.homing = True
        self._t_start = time.ticks_ms()
        self._s_start = self.steps

    @micropython.native
    def can_move(self, direction):
        """False si ya llegó al destino del bloque (o al tope) en esa dirección."""
        if direction == "LTR":
            return self.steps < self.target
        if direction == "RTL":
            return self.steps > self.target
        return False

    def _steps_left(self, direction):
        """Pasos que faltan para llegar al destino del bloque."""
        return abs(self.target - self.steps)

    def is_moving(self):
        """True mientras el motor esté girando (bloque activo o final del recorrido) y no haya llegado."""
        d = self.direction or self.finish_dir
        return d is not None and self.can_move(d)

    def degrees(self):
        """Posición actual en grados (0 = punta izquierda)."""
        return round(self.steps * 360 / self.per_rev)

    def _release(self):
        """Apaga las bobinas para que el motor no se caliente en reposo."""
        for c in self.coils:
            c.value(0)

    @micropython.native
    def _step(self, forward):
        """Avanza o retrocede una fase de la secuencia y la escribe en las bobinas."""
        self.phase = (self.phase + (1 if forward else -1)) % self.nphases
        if self.masks is not None:
            # Escribe las 4 bobinas de golpe en los registros del GPIO (mucho más rápido que 4 Pin.value)
            set_mask, clr_mask = self.masks[self.phase]
            mem32[GPIO_OUT_W1TC] = clr_mask
            mem32[GPIO_OUT_W1TS] = set_mask
            return
        for coil, level in zip(self.coils, self.sequence[self.phase]):
            coil.value(level)

    @micropython.native
    def _active_direction(self):
        """Dirección en la que hay que dar el siguiente paso, o None si ya no hay que moverse."""
        d = self.direction
        if d is None:
            d = self.finish_dir
            if d is not None and not self.can_move(d):
                self.finish_dir = None          # llegó a su destino: termina el recorrido
                self._report("se estacionó en la punta izquierda" if self.homing else "terminó después del bloque")
                self.homing = False
                return None
        if d is not None and not self.can_move(d):
            return None
        return d

    @micropython.native
    def _interval_us(self, d):
        """µs hasta el siguiente paso: reparte los pasos que faltan en el tiempo que queda del bloque."""
        if self.direction is None:
            return self.min_us                  # terminando tras el bloque: velocidad máxima
        left = self._steps_left(d)
        remaining_us = time.ticks_diff(self.deadline, time.ticks_ms()) * 1000
        if left <= 0 or remaining_us <= 0:
            return self.min_us
        # Se restan ~STEP_OVERHEAD_US por paso: lo que tarda el propio programa en dar cada paso
        return max(self.min_us, remaining_us // left - STEP_OVERHEAD_US)

    @micropython.native
    def _ramp_us(self):
        """Arranque suave: empieza lento (STEPPER_START_MS) y acelera hasta la velocidad máxima en
        STEPPER_RAMP_STEPS pasos. Sin rampa el 28BYJ-48 se traba a velocidades altas y se salta pasos."""
        if self._run >= self.ramp_steps:
            return 0
        return self.start_us - (self.start_us - self.min_us) * self._run // self.ramp_steps

    async def run(self):
        """Tarea asíncrona: da los pasos con la separación que calcula _interval_us.

        A velocidad alta los pasos se dan en ráfagas cronometradas de hasta BURST_MS; a velocidad
        baja se cede el turno entre paso y paso para no frenar el Bluetooth.
        """
        energized = False
        next_us = time.ticks_us()
        while True:
            d = self._active_direction()
            if d is None:
                if energized:
                    self._release()
                    energized = False
                await asyncio.sleep_ms(20)
                self._run = 0
                next_us = time.ticks_us()
                continue
            iv = max(self._interval_us(d), self._ramp_us())   # bloque nuevo más rápido: no esperar el paso viejo
            if time.ticks_diff(next_us, time.ticks_us()) > iv:
                next_us = time.ticks_add(time.ticks_us(), iv)
            burst_start = time.ticks_ms()
            wait = 0
            while True:
                wait = time.ticks_diff(next_us, time.ticks_us())
                if wait > 0:
                    if wait > SLEEP_US or time.ticks_diff(time.ticks_ms(), burst_start) >= BURST_MS:
                        break
                    time.sleep_us(wait)
                d = self._active_direction()
                if d is None:
                    wait = 0
                    break
                ltr = d == "LTR"
                self._step(ltr == config.STEPPER_LTR_CLOCKWISE)
                self.steps += 1 if ltr else -1
                if d != self._run_dir:              # cambio de dirección: vuelve a acelerar desde lento
                    self._run_dir = d
                    self._run = 0
                self._run += 1
                energized = True
                interval = max(self._interval_us(d), self._ramp_us())
                now = time.ticks_us()
                # Nunca dos pasos más juntos que el 90 % del intervalo: si el Bluetooth atrasó un paso,
                # no se recupera con pasos dobles (el motor se los saltaría)
                next_us = time.ticks_add(next_us, interval)
                earliest = time.ticks_add(now, interval * 9 // 10)
                if time.ticks_diff(earliest, next_us) > 0:
                    next_us = earliest
            if wait > SLEEP_US:
                await asyncio.sleep_ms(min(20, wait // 1000))
            else:
                await asyncio.sleep_ms(0)
