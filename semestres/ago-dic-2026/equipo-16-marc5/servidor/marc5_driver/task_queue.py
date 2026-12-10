### ============================================
### Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
### Archivo:   task_queue.py
### Objetivo:  Validar restricciones articulares y compilar los tramos de MoveIt Task Constructor para precarga
### Equipo:    Hernández Hernández José Manuel, Sepúlveda Becerra Frida Paulina, Silva Sánchez Enrique
### Materia:   Sistemas Programables — ISC TecNM León
### Semestre:  ago-dic-2026
### ============================================
"""Compilación de los tramos validados por MoveIt para la cola de la ESP32."""
from dataclasses import dataclass

from .core import ARM, GRIPPER, HOME, NAMES, Plan, Point
# Periodo de muestreo en segundos (20 ms) y capacidad máxima de segmentos del ESP32
QUEUE_SAMPLE_PERIOD = .020
# En el robot se valida la capacidad real consultando QINFO.
QUEUE_LIMITS = (96, 16384)


def reference_difference(expected, observed):
    """Compara dos vectores de pulsos y reporta si existe desfase entre ejes."""
    return ', '.join(f'{name} (esperado {before}, recibido {after})'
                     for name, before, after in zip(NAMES, expected, observed) if before != after)


@dataclass(frozen=True)
class Trajectory:
    """Representa una trayectoria articular normalizada proveniente de mensajes ROS 2."""
    names: tuple
    points: tuple

    @classmethod
    def from_msg(cls, message, *, program=False):
        """Convierte un mensaje JointTrajectory de ROS 2 ordenando los ejes del robot."""
        incoming = tuple(message.joint_names)
        names = NAMES if program else ARM if set(incoming) == set(ARM) else GRIPPER
        if len(incoming) != len(names) or set(incoming) != set(names):
            raise ValueError('Conjunto de articulaciones incompatible con la cola')
        indices = [incoming.index(name) for name in names]

        def ordered(values):
            if not len(values):
                return ()
            if len(values) != len(names):
                raise ValueError('Dimensión incorrecta en un punto de la cola')
            return tuple(values[i] for i in indices)

        return cls(names, tuple(
            Point(p.time_from_start.sec + p.time_from_start.nanosec/1e9,
                  ordered(p.positions), ordered(p.velocities), ordered(p.accelerations))
            for p in message.points))

    def matches(self, other):
        """Verifica con tolerancia numérica si dos trayectorias son idénticas."""
        if self.names != other.names or len(self.points) != len(other.points):
            return False
        for a, b in zip(self.points, other.points):
            # MoveIt reconstruye los tiempos acumulando duraciones entre nudos.
            if not abs(a.time - b.time) <= 1e-6:
                return False
            for x, y in ((a.positions, b.positions), (a.velocities, b.velocities),
                         (a.accelerations, b.accelerations)):
                if len(x) != len(y) or not all(abs(i-j) <= 1e-8 for i, j in zip(x, y)):
                    return False
        return True


@dataclass(frozen=True)
class Entry:
    """Unidad individual dentro de la cola de ejecución (tramo discretizado)."""
    tid: int
    trajectory: Trajectory
    plan: Plan
    label: str = ''


@dataclass
class TaskQueue:
    """Agrupa y valida todos los tramos de un ciclo completo antes de subirlos al ESP32."""
    id: int
    entries: tuple
    segments: int
    armed: bool = False
    completed: int = 0

    @classmethod
    def build(cls, solution, current, calibration, next_id, limits, canceled, *, program=False):
        """Procesa una solución de MoveIt Task Constructor y genera los segmentos de hardware."""
        max_plans, max_segments = limits
        if program and len(solution.sub_trajectory) != 1:
            raise ValueError('Envía el ciclo lineal como una sola trayectoria')
        entries = []
        segments = 0
        queue_id = next_id()
        for sub in solution.sub_trajectory:
            if canceled():
                raise InterruptedError('Precarga cancelada')
            if sub.trajectory.multi_dof_joint_trajectory.points:
                raise ValueError('La cola sólo admite las articulaciones del MARC-5')
            message = sub.trajectory.joint_trajectory
            if not message.points:
                continue  # Las etapas de escena las aplica MoveIt durante la ejecución.
            label = sub.info.comment
            trajectory = Trajectory.from_msg(message, program=program)
            expected = ('marc5_ciclo' if program else
                        'arm_controller' if trajectory.names == ARM else 'gripper_controller')
            if list(sub.execution_info.controller_names) != [expected]:
                raise ValueError(f'El tramo requiere el controlador {expected}')
            # Verifica continuidad física entre el final del tramo anterior y el inicio del siguiente
            if label or program:
                first = trajectory.points[0]
                if first.time != 0.:
                    raise ValueError(f'{label}: falta la referencia al inicio del tramo')
                start = list(current)
                for joint, position in zip(trajectory.names, first.positions):
                    start[NAMES.index(joint)] = position
                difference = reference_difference(calibration.encode(current), calibration.encode(start))
                if difference:
                    raise ValueError(f'{label}: cambio de referencia en {difference}')
                # Restricción de hardware: J4 permanece fijo a 90° para proteger la fuente de 6V
            if program and any(abs(p.positions[4] - HOME[4]) > 1.e-9 for p in trajectory.points):
                raise ValueError('El ciclo exige J4 fijo en 90 grados')
            plan = Plan(trajectory.names, trajectory.points, current, calibration, QUEUE_SAMPLE_PERIOD,
                        program_capacity=max_segments if program else None)
            segments += len(plan.segments)
            entries.append(Entry(next_id(), trajectory, plan, label))
            current = calibration.decode(plan.segments[-1].raw)
        if not entries:
            raise ValueError('La solución MTC no contiene movimientos')
        if len(entries) > max_plans or segments > max_segments:
            raise ValueError(f'La precarga completa necesita {len(entries)} tramos y {segments} segmentos. '
                             f'La ESP32 anuncia {max_plans} tramos y {max_segments} segmentos. '
                             'Usa la imagen de precarga completa o comprueba los ajustes del recorrido.')
        return cls(queue_id, tuple(entries), segments)
