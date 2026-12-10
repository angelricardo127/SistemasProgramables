### ============================================
### Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
### Archivo:   core.py
### Objetivo:  Realizar conversiones cinemáticas, interpolación quíntica y cuantización a pulsos STEP/PWM
### Equipo:    Hernández Hernández José Manuel, Sepúlveda Becerra Frida Paulina, Silva Sánchez Enrique
### Materia:   Sistemas Programables — ISC TecNM León
### Semestre:  ago-dic-2026
### ============================================
"""Conversiones y validación de trayectorias; no depende de ROS ni de hardware."""
from dataclasses import dataclass
import bisect
import math
import numpy as np
from numpy.polynomial import Polynomial

NAMES = ('joint_0', 'joint_1', 'joint_2', 'joint_3', 'joint_4', 'joint_pinza')
ARM = NAMES[:5]
GRIPPER = NAMES[5:]
STEPS_PER_MOTOR_REV = 200 * 16
REDUCTION = 25
MOTOR_RPM = 150
PULSES_PER_REV = STEPS_PER_MOTOR_REV * REDUCTION
PULSES_PER_RAD = PULSES_PER_REV / (2 * math.pi)
GRIPPER_MAX = math.radians(70)
HOME = (0., 0., 0., 0., math.pi/2, GRIPPER_MAX)
LOWER = (-math.pi, -2*math.pi/3, -5*math.pi/6, -math.pi/2, 0., 0.)
UPPER = (math.pi, 2*math.pi/3, 5*math.pi/6, math.pi/2, math.pi, GRIPPER_MAX)
TICK_US = 20
MAX_SEGMENTS = 4096
MAX_PROGRAM_SEGMENTS = 16384
MIN_TICKS = 250
MAX_TICKS = 1250
MAX_PULSE_HZ = STEPS_PER_MOTOR_REV * MOTOR_RPM // 60
SAMPLE_PERIOD = .01
SERVO_MAX_US_PER_S = 250
VMAX = (MAX_PULSE_HZ / PULSES_PER_RAD,) * 4 + (.35, .35)
AMAX = (.20,)*4 + (.25, .25)
JMAX = (2.,)*4 + (1., 1.)
READY = f'READY NATIVE2 {MAX_SEGMENTS} {TICK_US} {MAX_PULSE_HZ} {PULSES_PER_REV} 1500 2167 0 0 1 1'


@dataclass(frozen=True)
class Calibration:
    step_signs: tuple = (1, 1, 1, 1)

    def __post_init__(self):
        if len(self.step_signs) != 4 or any(x not in (-1, 1) for x in self.step_signs):
            raise ValueError('step_signs debe contener cuatro valores +1 o -1')

    @staticmethod
    def pulse(degrees):
        return int(round(500 + 2000*degrees/180))

    def encode(self, q):
        validate_positions(q)
        steps = tuple(int(round(q[i]*PULSES_PER_RAD*self.step_signs[i])) for i in range(4))
        grip_deg = 90 + 60*q[5]/GRIPPER_MAX
        wrist_deg = 180 - math.degrees(q[4])  # Invierte J4 alrededor del HOME de 90°.
        return steps + (self.pulse(wrist_deg), self.pulse(grip_deg))

    def decode(self, raw):
        q = [raw[i]/(PULSES_PER_RAD*self.step_signs[i]) for i in range(4)]
        q.append(math.radians(180 - (raw[4]-500)*180/2000))
        q.append(GRIPPER_MAX*((raw[5]-500)*180/2000-90)/60)
        return tuple(min(UPPER[i], max(LOWER[i], x)) for i, x in enumerate(q))


def validate_positions(q):
    if len(q) != 6:
        raise ValueError('Se requieren seis posiciones independientes')
    for i, value in enumerate(q):
        if not math.isfinite(value) or not LOWER[i]-1e-8 <= value <= UPPER[i]+1e-8:
            raise ValueError(f'{NAMES[i]} fuera de límites: {value}')


@dataclass(frozen=True)
class Point:
    time: float
    positions: tuple
    velocities: tuple = ()
    accelerations: tuple = ()


@dataclass(frozen=True)
class Segment:
    ticks: int
    raw: tuple


def coefficients(p0, p1, h, v0, v1, a0, a1):
    """Hermite quíntico con continuidad de posición, velocidad y aceleración."""
    c0, c1, c2 = p0, v0*h, a0*h*h/2
    d, v, a = p1-c0-c1-c2, v1*h-c1-2*c2, a1*h*h-2*c2
    return Polynomial([c0, c1, c2, 10*d-4*v+a/2, -15*d+7*v-a, 6*d-3*v+a/2])


def extremes(poly):
    xs = [0., 1.]
    for root in poly.deriv().roots():
        if abs(complex(root).imag) < 1e-8 and 0 < complex(root).real < 1:
            xs.append(float(complex(root).real))
    return [float(poly(x)) for x in xs]


class Plan:
    def __init__(self, names, points, current, calibration=None, sample_period=SAMPLE_PERIOD,
                 calibration_mode=False, *, program_capacity=None):
        self.names = tuple(names)
        self.calibration = calibration or Calibration()
        self.start = tuple(current)
        self.max_segments = MAX_SEGMENTS
        validate_positions(self.start)
        if program_capacity is not None:
            if self.names != NAMES or not 1 <= program_capacity <= MAX_PROGRAM_SEGMENTS:
                raise ValueError('El ciclo lineal requiere los seis ejes y una capacidad válida')
            self.max_segments = program_capacity
        elif self.names not in (ARM, GRIPPER):
            # Se aceptan nombres desordenados, pero sólo el conjunto completo del controlador.
            if len(self.names) != len(set(self.names)) or set(self.names) not in (set(ARM), set(GRIPPER)):
                raise ValueError('Nombres incorrectos: usar los cinco ejes o sólo joint_pinza')
        if not points or len(points) > 20000:
            raise ValueError('Trayectoria vacía o demasiado grande')
        if not .005 <= sample_period <= .025:
            raise ValueError('sample_period debe estar entre 0.005 y 0.025 segundos')
        indices = [NAMES.index(name) for name in self.names]
        ps = []
        supplied_velocities = []
        previous = -1.
        for p in points:
            if not math.isfinite(p.time) or p.time < 0 or p.time <= previous:
                raise ValueError('time_from_start debe ser finito y estrictamente creciente')
            previous = p.time
            n = len(indices)
            if len(p.positions) != n or (p.velocities and len(p.velocities) != n) or (p.accelerations and len(p.accelerations) != n):
                raise ValueError('Dimensión incorrecta en posiciones, velocidades o aceleraciones')
            if p.accelerations and not p.velocities:
                raise ValueError('No se admiten aceleraciones sin velocidades')
            if not all(math.isfinite(x) for seq in (p.positions, p.velocities, p.accelerations) for x in seq):
                raise ValueError('La trayectoria contiene NaN o infinito')
            full = list(self.start)
            vel, acc = [0.]*6, [0.]*6
            for k, i in enumerate(indices):
                full[i] = p.positions[k]
                if p.velocities: vel[i] = p.velocities[k]
                if p.accelerations: acc[i] = p.accelerations[k]
            validate_positions(full)
            ps.append(Point(p.time, tuple(full), tuple(vel), tuple(acc)))
            supplied_velocities.append(bool(p.velocities))
        if ps[0].time == 0:
            if any(abs(ps[0].positions[i]-self.start[i]) > .005 for i in indices):
                raise ValueError('El inicio de la trayectoria no coincide con el estado del robot')
            if any(abs(v) > .01 for v in ps[0].velocities):
                raise ValueError('El robot debe iniciar en reposo')
            # El feedback está cuantizado a pulsos. Ajustar el nudo inicial al
            # contador real evita un salto dentro de la tolerancia de inicio.
            ps[0] = Point(0., self.start, (0.,)*6, (0.,)*6)
        else:
            ps.insert(0, Point(0., self.start, (0.,)*6, (0.,)*6))
            supplied_velocities.insert(0, True)
        if len(ps) < 2 or ps[-1].time <= 0:
            raise ValueError('Se necesitan al menos dos instantes distintos, contando el estado inicial')
        if any(abs(v) > .01 for v in ps[-1].velocities):
            raise ValueError('La trayectoria debe terminar en reposo')
        ps[-1] = Point(ps[-1].time, ps[-1].positions, (0.,)*6, (0.,)*6)
        # Las acciones de sólo posición conservan velocidad en los nudos
        # monótonos. En una inversión se exige velocidad cero.
        for k in range(1, len(ps)-1):
            if supplied_velocities[k]:
                continue
            left, point, right = ps[k-1:k+2]
            vel = []
            for before, value, after in zip(left.positions, point.positions, right.positions):
                incoming = (value-before)/(point.time-left.time)
                outgoing = (after-value)/(right.time-point.time)
                slope = math.copysign(min(abs(incoming), abs(outgoing)), incoming)
                vel.append(slope if incoming*outgoing > 0 else 0.)
            ps[k] = Point(point.time, point.positions, tuple(vel), point.accelerations)
        self.source_duration = ps[-1].time
        max_duration = self.max_segments * MAX_TICKS * TICK_US / 1e6
        if self.source_duration > max_duration:
            raise ValueError(f'Trayectoria demasiado larga para los {max_duration:g} s de memoria local')
        self.windows = []
        dilation = 1.
        for p, q in zip(ps, ps[1:]):
            h = q.time-p.time
            if h < TICK_US/1e6:
                raise ValueError('Nudos separados por menos de 20 µs')
            polys = []
            for i in range(6):
                poly = coefficients(p.positions[i], q.positions[i], h, p.velocities[i], q.velocities[i],
                                    p.accelerations[i], q.accelerations[i])
                position_extremes = extremes(poly)
                if min(position_extremes) < LOWER[i]-1e-7 or max(position_extremes) > UPPER[i]+1e-7:
                    raise ValueError(f'Interpolación fuera de límites: {NAMES[i]}')
                for derivative, limit in enumerate((VMAX[i], AMAX[i], JMAX[i]), 1):
                    peak = max(abs(x) for x in extremes(poly.deriv(derivative))) / h**derivative
                    dilation = max(dilation, (peak/limit)**(1/derivative))
                if calibration_mode:
                    max_delta = math.radians(3 if i < 4 else 10)
                    if any(max(abs(x-self.start[i]), abs(x-HOME[i])) > max_delta+1e-8
                           for x in position_extremes):
                        raise ValueError('Modo calibración: ±3° por motor o ±10° por servo cerca de HOME')
                polys.append(poly)
            self.windows.append((p.time, q.time, polys))
        self.ends = [w[1] for w in self.windows]
        self.final = ps[-1].positions
        self.duration = self.source_duration*dilation
        self.segments, self.peak_step_hz = self._sample(sample_period)
        self.segment_time = self.segments[0].ticks*TICK_US/1e6
        self.duration = len(self.segments)*self.segment_time

    def _sample(self, sample_period):
        max_duration = self.max_segments * MAX_TICKS * TICK_US / 1e6
        if self.duration > max_duration:
            raise ValueError(f'Trayectoria demasiado larga para los {max_duration:g} s de memoria local')
        count = min(self.max_segments, max(1, math.ceil(self.duration/sample_period)))
        targets = []
        previous = self.calibration.encode(self.start)
        step_peak = servo_peak = 0
        for k in range(1, count+1):
            raw = self.calibration.encode(self.position(self.duration*k/count))
            step_peak = max(step_peak, *(abs(a-b) for a,b in zip(raw[:4], previous[:4])))
            servo_peak = max(servo_peak, *(abs(a-b) for a,b in zip(raw[4:], previous[4:])))
            targets.append(raw)
            previous = raw
        # Un solo periodo mantiene el reloj del plan tras cuantizar las posiciones.
        ticks = max(MIN_TICKS, math.ceil(self.duration*1e6/(count*TICK_US)-1e-9),
                    math.ceil(step_peak*1e6/(MAX_PULSE_HZ*TICK_US)),
                    math.ceil((servo_peak-1)*1e6/(SERVO_MAX_US_PER_S*TICK_US)))
        if ticks > MAX_TICKS:
            raise ValueError('La trayectoria exige intervalos mayores de 25 ms')
        return [Segment(ticks, raw) for raw in targets], step_peak*1e6/(ticks*TICK_US)

    def position(self, seconds):
        seconds = max(0., min(1., seconds/self.duration))*self.source_duration
        i = min(bisect.bisect_left(self.ends, seconds), len(self.windows)-1)
        start, end, polys = self.windows[i]
        u = max(0., min(1., (seconds-start)/(end-start)))
        return tuple(float(p(u)) for p in polys)

    def sampled_position(self, seconds):
        """La simulación reproduce los mismos segmentos cuantizados del ESP32."""
        index = min(len(self.segments)-1, max(0, int(seconds/self.segment_time)))
        previous = self.segments[index-1].raw if index else self.calibration.encode(self.start)
        fraction = max(0., min(1., seconds/self.segment_time-index))
        raw = tuple(round(a+(b-a)*fraction) for a,b in zip(previous, self.segments[index].raw))
        return self.calibration.decode(raw)


class ExecutionMonitor:
    """Supervisa el avance y el estado terminal de una trayectoria local."""

    def __init__(self, tid, plan, started):
        self.tid = tid
        self.segment_count = len(plan.segments)
        self.final_ticks = sum(segment.ticks for segment in plan.segments)
        self.final_raw = plan.segments[-1].raw
        self.segment = self.ticks = 0
        self.last_advance = started

    def poll(self, state, now):
        if state is not None and state['tid'] == self.tid:
            segment, ticks = state['segment'], state['ticks']
            if not state['moving']:
                if (state['homed'] and state['enabled'] and segment == self.segment_count
                        and ticks == self.final_ticks and state['raw'] == self.final_raw):
                    return self.final_ticks * TICK_US / 1e6, True
                raise RuntimeError(
                    f'Plan {self.tid} se detuvo con {segment}/{self.segment_count} segmentos, '
                    f'{ticks}/{self.final_ticks} ticks y contadores {state["raw"]}. '
                    f'Contadores finales esperados {self.final_raw}.')
            if not (self.segment <= segment < self.segment_count and self.ticks <= ticks <= self.final_ticks):
                raise RuntimeError(f'Plan {self.tid} reportó avance incoherente. Segmento {segment}, ticks {ticks}.')
            if (segment, ticks) != (self.segment, self.ticks):
                self.segment, self.ticks = segment, ticks
                self.last_advance = max(self.last_advance, state['received'])

        progress = f'{self.segment}/{self.segment_count} segmentos y {self.ticks}/{self.final_ticks} ticks'
        if now - self.last_advance > 1.5:
            raise RuntimeError(f'Plan {self.tid} lleva más de 1.5 s sin avance. Último reporte con {progress}.')
        return self.ticks * TICK_US / 1e6, False
