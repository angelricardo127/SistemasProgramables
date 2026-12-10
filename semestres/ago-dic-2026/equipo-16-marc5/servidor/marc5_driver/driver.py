### ============================================
### Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
### Archivo:   driver.py
### Objetivo:  Gestionar acciones de trayectoria, servicios de control y publicación de estados articulares en ROS 2
### Equipo:    Hernández Hernández José Manuel, Sepúlveda Becerra Frida Paulina, Silva Sánchez Enrique
### Materia:   Sistemas Programables — ISC TecNM León
### Semestre:  ago-dic-2026
### ============================================
import json
import secrets
import threading
import time
import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from control_msgs.action import FollowJointTrajectory
from sensor_msgs.msg import JointState
from std_srvs.srv import SetBool, Trigger
from trajectory_msgs.msg import JointTrajectoryPoint
from .core import (NAMES, ARM, GRIPPER, HOME, MAX_PROGRAM_SEGMENTS, Calibration, Point, Plan, ExecutionMonitor,
                   MOTOR_RPM, PULSES_PER_REV, READY, SAMPLE_PERIOD, STEPS_PER_MOTOR_REV)
from .transport import USBTransport
from .task_queue import QUEUE_LIMITS, TaskQueue, Trajectory, reference_difference


MAX_STATE_AGE = .5


def seconds(duration):
    return duration.sec + duration.nanosec/1e9


def set_duration(duration, value):
    ns = max(0, round(value*1e9))
    duration.sec, duration.nanosec = divmod(ns, 1_000_000_000)


class Driver(Node):
    def __init__(self):
        super().__init__('marc5_driver')
        defaults = dict(mode='sim', port='/dev/ttyUSB0', baud=115200, calibration_mode=True,
                        sample_period=SAMPLE_PERIOD, step_signs=[1,1,1,1],
                        task_queue=False, ciclo_lineal=False)
        for name, value in defaults.items():
            self.declare_parameter(name, value)
        get = lambda name: self.get_parameter(name).value
        self.mode = get('mode')
        if self.mode not in ('sim', 'esp32'):
            raise ValueError('mode debe ser sim o esp32')
        self.calibration = Calibration(tuple(get('step_signs')))
        self.calibration_mode = bool(get('calibration_mode'))
        self.sample_period = float(get('sample_period'))
        self.linear_program = get('ciclo_lineal')
        self.task_queue = get('task_queue') or self.linear_program
        self.cycle = None
        self.queue_limits = (1, MAX_PROGRAM_SEGMENTS) if self.linear_program else QUEUE_LIMITS
        if self.task_queue:
            from moveit_task_constructor_msgs.action import ExecuteTaskSolution
            self.queue_action = ExecuteTaskSolution
        self.transport = None
        if self.mode == 'esp32':
            self.transport = USBTransport(get('port'), int(get('baud')), expected_ready=READY)
            if self.task_queue:
                try:
                    if self.linear_program:
                        self.queue_limits = 1, min(MAX_PROGRAM_SEGMENTS, self.transport.program_capacity())
                    else:
                        self.queue_limits = self.transport.queue_limits()
                    if min(self.queue_limits) < 1:
                        raise ValueError('Capacidad de cola inválida')
                except Exception as exc:
                    self.transport.close()
                    required = 'MARC-5 Lineal' if self.linear_program else 'de apilado con soporte de cola'
                    raise RuntimeError(f'El lanzamiento requiere la imagen ESP32 {required}') from exc
        self.q = HOME
        self.ready = self.mode == 'sim'
        self.busy = False
        self.busy_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.active_plan = None
        self.sim_start = None
        self.tid = secrets.randbelow(1_000_000_000)
        self.last_ping = 0.
        self.last_abort = None
        group = ReentrantCallbackGroup()
        self.publisher = self.create_publisher(JointState, '/joint_states', 10)
        self.timer = self.create_timer(.02, self.publish_state, callback_group=group)
        self.servers = []
        controllers = ('marc5_ciclo',) if self.linear_program else ('arm_controller', 'gripper_controller')
        for name in controllers:
            self.servers.append(ActionServer(
                self, FollowJointTrajectory, '/'+name+'/follow_joint_trajectory',
                execute_callback=self.execute, goal_callback=self.goal,
                cancel_callback=lambda _: CancelResponse.ACCEPT, callback_group=group))
        for name, callback in [('confirm_home', self.home), ('stop', self.stop),
                               ('disable', self.disable), ('status', self.status)]:
            self.create_service(Trigger, '/marc5/'+name, callback, callback_group=group)
        if self.task_queue:
            self.preload_server = ActionServer(
                self, self.queue_action, '/marc5/cargar_cola',
                execute_callback=self.preload, goal_callback=self.preload_goal,
                cancel_callback=lambda _: CancelResponse.ACCEPT, callback_group=group)
            self.create_service(SetBool, '/marc5/activar_cola', self.control_queue, callback_group=group)
        self.get_logger().info(
            f'MARC-5 modo={self.mode}, {MOTOR_RPM} RPM nominales máximas, '
            f'{PULSES_PER_REV} pulsos/vuelta articular.')
        if self.task_queue:
            plans, segments = self.queue_limits
            if self.linear_program:
                self.get_logger().info(f'Capacidad de un programa completo: {segments} muestras.')
            else:
                self.get_logger().info(f'Capacidad de cola: {plans} tramos, {segments} segmentos.')
        if self.transport:
            self.get_logger().info('Confirma el cero físico con /marc5/confirm_home. Posición estimada por pulsos.')
            if self.calibration_mode:
                self.get_logger().info('Modo calibración cerca de HOME: ±3° para J0–J3, ±10° por servo.')

    def refresh(self):
        if self.transport:
            state = self.transport.snapshot()
            if state:
                self.q = self.calibration.decode(state['raw'])
            reason = self.transport.fault
            if reason is None:
                if self.stop_event.is_set():
                    reason = 'Parada activa. Confirma la referencia física antes de mover'
                elif not state:
                    reason = 'Sin estado válido de la ESP32'
                elif time.monotonic()-state['received'] >= MAX_STATE_AGE:
                    stats = self.transport.rx_stats()
                    reason = (f'Telemetría USB vencida tras {time.monotonic()-state["received"]:.3f} s sin STATE válido. '
                              f'Tramas descartadas: {stats["discarded_frames"]}. '
                              f'Último descarte: {stats["last_error"] or "ninguno"}')
                elif not state['homed']:
                    reason = 'La ESP32 perdió la referencia física (homed=false)'
                elif not state['enabled']:
                    reason = 'La ESP32 deshabilitó los motores (enabled=false)'
            self.ready = reason is None
            return reason
        elif self.active_plan is not None and self.sim_start is not None:
            self.q = self.active_plan.sampled_position(time.monotonic()-self.sim_start)
        return None

    def publish_state(self):
        try:
            self.refresh()
            now = time.monotonic()
            if self.transport and not self.stop_event.is_set() and now-self.last_ping >= .2:
                state = self.transport.snapshot()
                # Una demora breve en STATE no controla el reloj STEP ni el PING.
                if not self.transport.fault and state and state['homed'] and state['enabled']:
                    if self.ready or self.busy:
                        self.transport.send('PING')
                        self.last_ping = now
            if not self.ready:
                return
            message = JointState()
            message.header.stamp = self.get_clock().now().to_msg()
            message.name, message.position = list(NAMES), list(self.q)
            self.publisher.publish(message)
        except Exception as exc:
            self.ready = False
            if self.transport:
                self.transport.fault = str(exc)

    def next_tid(self):
        self.tid = self.tid % 2147483647 + 1
        return self.tid

    def preload_goal(self, _):
        self.refresh()
        with self.busy_lock:
            if self.busy or not self.ready or self.cycle is not None:
                self.get_logger().warn('Precarga rechazada: referencia, ocupación o cola anterior')
                return GoalResponse.REJECT
            if self.transport and self.calibration_mode:
                self.get_logger().warn('Desactiva el modo de calibración para cargar el ciclo')
                return GoalResponse.REJECT
            self.busy = True
        return GoalResponse.ACCEPT

    def preload(self, handle):
        result = self.queue_action.Result()
        canceled = lambda: handle.is_cancel_requested or self.stop_event.is_set() or not rclpy.ok()
        uploading = False
        try:
            reason = self.refresh()
            if not self.ready:
                raise RuntimeError(reason or 'Falta referencia')
            cycle = TaskQueue.build(handle.request.solution, self.q, self.calibration,
                                    self.next_tid, self.queue_limits, canceled, program=self.linear_program)
            start = time.monotonic()
            if self.transport:
                uploading = True
                if self.linear_program:
                    self.get_logger().info(f'Cargando el programa completo de {cycle.segments} muestras.')
                    entry = cycle.entries[0]
                    self.transport.upload(entry.tid, entry.plan, canceled, program=True)
                else:
                    self.get_logger().info(f'Cargando {len(cycle.entries)} tramos y {cycle.segments} segmentos.')
                    self.transport.upload_queue(cycle, canceled)
            with self.busy_lock:
                if canceled():
                    raise InterruptedError('Precarga cancelada')
                self.cycle = cycle
            result.error_code.val = result.error_code.SUCCESS
            handle.succeed()
            self.last_abort = None
            if self.linear_program:
                self.get_logger().info(f'Programa {cycle.entries[0].tid} listo en {time.monotonic()-start:.2f} s.')
            else:
                self.get_logger().info(f'Cola {cycle.id} lista con {len(cycle.entries)} tramos y '
                                       f'{cycle.segments} segmentos en {time.monotonic()-start:.2f} s.')
        except Exception as exc:
            if uploading:
                try:
                    self.transport.drop_queue()
                except Exception as cleanup:
                    self.get_logger().error('No se pudo descartar la precarga: '+str(cleanup))
            with self.busy_lock:
                self.cycle = None
            self.last_abort = str(exc)
            self.get_logger().error('Precarga: '+str(exc))
            if handle.is_cancel_requested:
                result.error_code.val = result.error_code.PREEMPTED
                handle.canceled()
            else:
                result.error_code.val = result.error_code.FAILURE
                handle.abort()
        finally:
            with self.busy_lock:
                self.busy = False
        return result

    def control_queue(self, request, response):
        with self.busy_lock:
            cycle = self.cycle
            stopping = self.busy and not request.data and cycle is not None and cycle.armed
            if self.busy and not stopping:
                response.message = 'El controlador está ocupado'
                return response
            if request.data:
                reason = self.refresh()
                if not self.ready or not cycle or cycle.armed:
                    response.message = reason or 'Genera y precarga una cola nueva'
                    return response
                start = cycle.entries[0].plan.start
                if self.calibration.encode(self.q) != self.calibration.encode(start):
                    response.message = 'La posición cambió después de precargar la cola'
                    return response
                cycle.armed = True
                response.success, response.message = True, f'Cola {cycle.id} autorizada'
                return response
            self.busy = True
            self.cycle = None
            if stopping:
                self.stop_event.set()
        try:
            if stopping:
                self._halt()
            elif self.transport:
                self.transport.drop_queue()
            complete = cycle is not None and cycle.completed == len(cycle.entries)
            response.success = True
            response.message = 'COLA_COMPLETA' if complete and not stopping else 'Cola descartada'
        except Exception as exc:
            response.message = str(exc)
        finally:
            if not stopping:
                with self.busy_lock:
                    self.busy = False
        return response

    def goal(self, request):
        self.refresh()
        stamp = seconds(request.trajectory.header.stamp)
        now = self.get_clock().now().nanoseconds/1e9
        reason = None
        if not self.ready:
            reason = 'Falta referencia manual, conexión USB o feedback reciente'
        elif not request.trajectory.points:
            reason = 'Trayectoria vacía'
        elif set(request.trajectory.joint_names) not in (
                (set(NAMES),) if self.linear_program else (set(ARM), set(GRIPPER))):
            reason = 'Conjunto de articulaciones incorrecto'
        elif stamp and stamp < now-.1:
            reason = 'Marca de tiempo de trayectoria antigua'
        elif stamp > now+30:
            reason = 'Inicio solicitado más de 30 segundos en el futuro'
        # No se informa una medición de velocidad/aceleración que no existe.
        elif any(t.velocity != 0 or t.acceleration != 0 for t in list(request.path_tolerance)+list(request.goal_tolerance)):
            reason = 'Sólo se admiten tolerancias de posición estimada'
        with self.busy_lock:
            if self.busy:
                reason = 'Otro controlador está ejecutando o cargando una trayectoria'
            elif self.task_queue and (not self.cycle or not self.cycle.armed or
                                      self.cycle.completed == len(self.cycle.entries)):
                reason = 'El lanzamiento de apilado requiere una cola autorizada por /marc5_apilado/ejecutar'
            if reason:
                self.get_logger().warn('Objetivo rechazado: '+reason)
                return GoalResponse.REJECT
            self.busy = True
        return GoalResponse.ACCEPT

    def _halt(self):
        self.stop_event.set()
        self.ready = False
        with self.busy_lock:
            self.cycle = None
        if self.transport:
            self.transport.stop()  # Mantiene par de sostén; invalida la referencia.
        self.active_plan = None
        self.sim_start = None

    def feedback(self, handle, plan, elapsed, actual):
        fb = FollowJointTrajectory.Feedback()
        fb.header.stamp = self.get_clock().now().to_msg()
        fb.joint_names = list(plan.names)
        desired = plan.sampled_position(elapsed)
        indices = [NAMES.index(n) for n in plan.names]
        fb.desired = JointTrajectoryPoint()
        fb.actual = JointTrajectoryPoint()
        fb.error = JointTrajectoryPoint()
        fb.desired.positions = [desired[i] for i in indices]
        fb.actual.positions = [actual[i] for i in indices]
        fb.error.positions = [desired[i]-actual[i] for i in indices]
        event_time = elapsed * plan.source_duration / plan.duration if self.linear_program else elapsed
        for point in (fb.desired, fb.actual, fb.error):
            set_duration(point.time_from_start, event_time)
        handle.publish_feedback(fb)
        return dict(zip(plan.names, fb.error.positions))

    def execute(self, handle):
        result = FollowJointTrajectory.Result()
        started = False
        uploading = False
        cycle = None
        stage = None
        try:
            reason = self.refresh()
            if not self.ready:
                raise RuntimeError(reason or 'El controlador perdió su referencia')
            request = handle.request
            path_tolerance = {t.name: t.position for t in request.path_tolerance if t.position > 0}
            goal_tolerance = {t.name: t.position for t in request.goal_tolerance if t.position > 0}
            canceled = lambda: handle.is_cancel_requested or self.stop_event.is_set() or not rclpy.ok()
            if canceled():
                raise InterruptedError('Cancelado antes de iniciar')
            if self.task_queue:
                with self.busy_lock:
                    cycle = self.cycle
                    if not cycle or not cycle.armed or cycle.completed == len(cycle.entries):
                        raise RuntimeError('Falta un tramo autorizado en la cola')
                    entry = cycle.entries[cycle.completed]
                stage = entry.label if self.linear_program else f'Tramo {cycle.completed+1}/{len(cycle.entries)}'
                if entry.label and not self.linear_program:
                    stage += f' · {entry.label}'
                if not entry.trajectory.matches(Trajectory.from_msg(request.trajectory, program=self.linear_program)):
                    raise ValueError('MoveIt solicitó una trayectoria distinta de la precargada')
                tid, plan = entry.tid, entry.plan
                difference = reference_difference(self.calibration.encode(plan.start), self.calibration.encode(self.q))
                if difference:
                    raise ValueError(f'Los contadores de inicio cambiaron en {difference}')
                self.get_logger().info(stage)
            else:
                points = [Point(seconds(p.time_from_start), tuple(p.positions),
                                tuple(p.velocities), tuple(p.accelerations))
                          for p in request.trajectory.points]
                plan = Plan(request.trajectory.joint_names, points, self.q, self.calibration,
                            self.sample_period, self.calibration_mode and self.transport is not None)
                tid = self.next_tid()
            if self.transport and cycle is None:
                uploading = True
                upload_start = time.monotonic()
                self.transport.upload(tid, plan, canceled)
                self.get_logger().info(f'Plan {tid} cargado en {time.monotonic()-upload_start:.3f} s.')
            stamp = seconds(request.trajectory.header.stamp)
            while stamp and self.get_clock().now().nanoseconds/1e9 < stamp:
                if canceled(): raise InterruptedError('Cancelado antes del instante inicial')
                time.sleep(.01)
            if canceled(): raise InterruptedError('Cancelado durante la carga')
            if self.transport:
                reason = self.refresh()
                if reason:
                    raise RuntimeError(reason)
                started = True  # Un START con ACK perdido también requiere STOP.
                self.transport.start(tid)
            else:
                self.active_plan = plan
                self.sim_start = time.monotonic()
            started = True
            start = time.monotonic()
            monitor = None
            if self.transport:
                monitor = ExecutionMonitor(tid, plan, start)
                rpm = plan.peak_step_hz*60/STEPS_PER_MOTOR_REV
                self.get_logger().info(
                    f'Plan {tid}: {len(plan.segments)} segmentos, {plan.duration:.3f} s, pico nominal {rpm:.1f} RPM.')
            while True:
                if canceled(): raise InterruptedError('Movimiento cancelado')
                reason = self.refresh()
                now = time.monotonic()
                elapsed = now-start
                actual = self.q
                if self.transport:
                    state = self.transport.snapshot()
                    if self.transport.fault or (state and not (state['homed'] and state['enabled'])):
                        raise RuntimeError(reason or 'El controlador perdió su referencia')
                    fresh = state and now-state['received'] < MAX_STATE_AGE
                    elapsed, finished = monitor.poll(state if fresh else None, now)
                    if not fresh:
                        time.sleep(.02)
                        continue
                    actual = self.calibration.decode(state['raw'])
                else:
                    finished = elapsed >= plan.duration
                errors = self.feedback(handle, plan, min(elapsed, plan.duration), actual)
                if any(abs(errors.get(n, 0.)) > tol for n, tol in path_tolerance.items()):
                    result.error_code = FollowJointTrajectory.Result.PATH_TOLERANCE_VIOLATED
                    raise RuntimeError('Tolerancia de seguimiento estimado excedida')
                if finished:
                    if not self.transport:
                        actual = plan.sampled_position(plan.duration)
                    self.q = actual
                    for n in plan.names:
                        i = NAMES.index(n)
                        if abs(plan.final[i]-actual[i]) > goal_tolerance.get(n, .005):
                            result.error_code = FollowJointTrajectory.Result.GOAL_TOLERANCE_VIOLATED
                            raise RuntimeError('El contador final no coincide con el objetivo')
                    completion = self.transport.completion if self.transport else None
                    if completion and completion['tid'] == tid:
                        self.get_logger().info(
                            f'Plan {tid}: {completion["elapsed_us"]/1e6:.3f} s en la ESP32, '
                            f'atraso máximo de STEP {completion["peak_late_us"]} µs.')
                    elif self.transport:
                        self.get_logger().info(f'Plan {tid} verificado por estado final.')
                    break
                time.sleep(.02)
            if canceled(): raise InterruptedError('Movimiento cancelado')
            if cycle is not None:
                with self.busy_lock:
                    if self.cycle is not cycle or canceled():
                        raise InterruptedError('Ciclo cancelado')
                    cycle.completed += 1
            handle.succeed()
            result.error_code = FollowJointTrajectory.Result.SUCCESSFUL
            result.error_string = 'Final confirmado por el ESP32; posición estimada por pulsos' if self.transport else 'Ejecución virtual completada'
        except InterruptedError as exc:
            self.last_abort = f'{stage}: {exc}' if stage else str(exc)
            self._try_halt()
            if handle.is_cancel_requested:
                handle.canceled()
            else:
                handle.abort()
            result.error_code = FollowJointTrajectory.Result.PATH_TOLERANCE_VIOLATED
            result.error_string = self.last_abort
        except Exception as exc:
            self.last_abort = f'{stage}: {exc}' if stage else str(exc)
            if started or uploading:
                self._try_halt()
            elif cycle is not None:
                with self.busy_lock:
                    cycle.armed = False
            handle.abort()
            if result.error_code == 0:
                result.error_code = FollowJointTrajectory.Result.INVALID_GOAL if not started else FollowJointTrajectory.Result.PATH_TOLERANCE_VIOLATED
            result.error_string = self.last_abort
            self.get_logger().error(result.error_string)
        finally:
            self.active_plan = None
            self.sim_start = None
            with self.busy_lock:
                self.busy = False
        return result

    def _try_halt(self):
        try:
            self._halt()
        except Exception as exc:
            self.get_logger().error('No se pudo confirmar STOP: '+str(exc))

    def home(self, _, response):
        with self.busy_lock:
            if self.busy:
                response.success, response.message = False, 'Detén la trayectoria antes de confirmar el cero'
                return response
            self.busy = True
            self.cycle = None
        try:
            if self.transport:
                self.transport.home()
            else:
                self.q, self.ready = HOME, True
            self.stop_event.clear()
            response.success = True
            response.message = ('Referencia manual aceptada. J0–J3 a cero, muñeca a 90° '
                                'y pinza abierta a 150° de servo.')
        except Exception as exc:
            response.success, response.message = False, str(exc)
        finally:
            with self.busy_lock:
                self.busy = False
        return response

    def stop(self, _, response):
        try:
            self._halt()
            response.success, response.message = True, 'Detenido con sostén. Referencia invalidada; vuelve a establecer el cero manual.'
        except Exception as exc:
            response.success, response.message = False, str(exc)
        return response

    def disable(self, _, response):
        self.stop_event.set()
        self.ready = False
        with self.busy_lock:
            self.cycle = None
        try:
            if self.transport: self.transport.disable()
            response.success, response.message = True, 'Motores desenergizados; referencia invalidada.'
        except Exception as exc:
            response.success, response.message = False, str(exc)
        return response

    def status(self, _, response):
        ready_reason = self.refresh()
        with self.busy_lock:
            cycle = self.cycle
            queue = dict(id=cycle.id, armed=cycle.armed, completed=cycle.completed,
                         plans=len(cycle.entries), segments=cycle.segments,
                         loaded_plans=len(cycle.entries)) if cycle else None
        queue_capacity = dict(zip(('plans', 'segments'), self.queue_limits)) if self.task_queue else None
        response.success = True
        response.message = json.dumps(dict(mode=self.mode, ready=self.ready, busy=self.busy,
                                          calibration_mode=self.calibration_mode, positions_rad=self.q,
                                          firmware=self.transport.snapshot() if self.transport else None,
                                          fault=self.transport.fault if self.transport else None,
                                          usb_rx=self.transport.rx_stats() if self.transport else None,
                                          ready_reason=ready_reason, last_abort=self.last_abort,
                                          timing=self.transport.completion if self.transport else None,
                                          queue_capacity=queue_capacity, queue=queue), ensure_ascii=False)
        return response

    def close(self):
        self._try_halt()
        if self.transport: self.transport.close()


def main(args=None):
    rclpy.init(args=args)
    node = None
    executor = MultiThreadedExecutor(num_threads=4)
    try:
        node = Driver()
        executor.add_node(node)
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        if node:
            node.close()
        executor.shutdown(timeout_sec=3)
        if node: node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
