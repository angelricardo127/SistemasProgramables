### ============================================
### Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
### Archivo:   transport.py
### Objetivo:  Implementar el protocolo serial USB-UART con verificación CRC y precarga por lotes al ESP32
### Equipo:    Hernández Hernández José Manuel, Sepúlveda Becerra Frida Paulina, Silva Sánchez Enrique
### Materia:   Sistemas Programables — ISC TecNM León
### Semestre:  ago-dic-2026
### ============================================
"""Capa de transporte serial USB-UART entre ROS 2 y el microcontrolador ESP32 DevKit V1."""
import queue
import threading
import time
from .protocol import frame, unframe


MAX_RX_LINE = 256
RESPONSE_PREFIXES = (b'STATE ', b'DONE ', b'FAULT ', b'OK ', b'ERR ', b'READY ')


class USBTransport:
    """Gestiona la conexión serial asíncrona, telemetría y precarga de trayectorias con CRC."""
    def __init__(self, port, baud, expected_ready):
        """Abre el puerto serie a 115200 bps y realiza el handshake inicial (HELLO/READY)."""
        import serial
        self._serial = serial.Serial(port=None, baudrate=baud, timeout=.1, write_timeout=.5)
        self._serial.dtr = False
        self._serial.rts = False
        self._serial.port = port
        self._serial.open()
        self.write_lock = threading.Lock()
        self.request_lock = threading.Lock()
        self.state_lock = threading.Lock()
        self.replies = queue.Queue()
        self.state = None
        self.fault = None
        self.discarded_frames = 0
        self.last_rx_error = None
        self.completion = None
        self.closed = False
        # Hilo en segundo plano para lectura continua sin bloquear el nodo ROS 2
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        # Algunas placas reinician al abrir USB, incluso con DTR/RTS desactivados.
        deadline = time.monotonic()+5
        try:
            while True:
                try:
                    response = self.request('HELLO', 'READY ', timeout=.5)
                except TimeoutError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError('El ESP32 no respondió a HELLO. Comprueba el firmware y el puerto.') from None
                else:
                    if response.split() != expected_ready.split():
                        raise RuntimeError('Firmware incompatible: se esperaba '+expected_ready+' y se recibió '+response)
                    break
        except BaseException:
            self.close()
            raise

    def _read(self):
        line = bytearray()
        dropping = False
        while not self.closed:
            try:
                data = self._serial.read(min(self._serial.in_waiting, MAX_RX_LINE) or 1)
            except Exception as exc:
                if not self.closed:
                    self.fault = f'Error USB de lectura: {exc}'
                return
            # Una lectura puede terminar entre bytes, también si vence su timeout.
            # El salto de línea, y después el CRC, delimitan la trama válida.
            while data:
                fragment, newline, data = data.partition(b'\n')
                if not dropping:
                    if len(line) + len(fragment) <= MAX_RX_LINE:
                        line.extend(fragment)
                    else:
                        dropping = True
                        self._discard('Trama demasiado larga')
                if newline:
                    if not dropping:
                        self._receive_line(bytes(line))
                    line.clear()
                    dropping = False

    def _discard(self, reason):
        with self.state_lock:
            self.discarded_frames += 1
            self.last_rx_error = str(reason)

    def _receive_line(self, line):
        if b'*' not in line and not line.startswith(RESPONSE_PREFIXES):
            return  # Texto de arranque de la placa.
        try:
            payload = unframe(line)
            fields = payload.split()
            if not fields:
                raise ValueError('Trama vacía')
            if fields[0] == 'STATE':
                if len(fields) != 13 or any(flag not in ('0', '1') for flag in fields[2:5]):
                    raise ValueError('STATE con formato incorrecto')
                state = dict(tid=int(fields[1]), moving=fields[2] == '1', homed=fields[3] == '1',
                             enabled=fields[4] == '1', raw=tuple(map(int, fields[5:11])),
                             segment=int(fields[11]), ticks=int(fields[12]), received=time.monotonic())
                with self.state_lock:
                    self.state = state
            elif fields[0] == 'DONE':
                if len(fields) != 4:
                    raise ValueError('DONE con formato incorrecto')
                tid, elapsed_us, peak_late_us = map(int, fields[1:])
                if tid <= 0 or elapsed_us < 0 or peak_late_us < 0:
                    raise ValueError('DONE con valores fuera de rango')
                self.completion = dict(tid=tid, elapsed_us=elapsed_us, peak_late_us=peak_late_us)
            elif fields[0] == 'FAULT':
                self.fault = payload
            elif fields[0] in ('OK', 'ERR', 'READY'):
                if fields[0] == 'ERR':
                    self.fault = payload
                self.replies.put(payload)
        except ValueError as exc:
            self._discard(exc)

    def rx_stats(self):
        with self.state_lock:
            return dict(discarded_frames=self.discarded_frames, last_error=self.last_rx_error)

    def _write(self, data):
        with self.write_lock:
            if self._serial.write(data) != len(data):
                raise OSError('Escritura USB incompleta')

    def send(self, payload):
        self._write(frame(payload))

    def _drain_replies(self):
        while True:
            try:
                self.replies.get_nowait()
            except queue.Empty:
                return

    def _expect(self, expected, timeout):
        try:
            reply = self.replies.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError('Sin respuesta a ' + expected.strip()) from None
        if reply.startswith('ERR'):
            raise RuntimeError(reply)
        matches = reply.startswith(expected) if expected.endswith(' ') else reply == expected
        if not matches:
            raise RuntimeError('Respuesta inesperada: '+reply)
        return reply

    def request(self, payload, expected, timeout=2.):
        with self.request_lock:
            self._drain_replies()
            self.send(payload)
            return self._expect(expected, timeout)

    def snapshot(self):
        with self.state_lock:
            return dict(self.state) if self.state else None

    def home(self):
        self.request('HOME', 'OK HOME', timeout=4.)
        self.fault = None

    def stop(self):
        self.request('STOP', 'OK STOP')

    def disable(self):
        self.request('DISABLE', 'OK DISABLE')

    def queue_limits(self):
        reply = self.request('QINFO', 'OK QINFO ')
        _, _, plans, segments = reply.split()
        return int(plans), int(segments)

    def program_capacity(self):
        reply = self.request('LINFO', 'OK LINFO ')
        return int(reply.split()[2])

    def drop_queue(self):
        self.request('QDROP', 'OK QDROP')

    def upload_queue(self, cycle, canceled):
        if canceled():
            raise InterruptedError('Precarga cancelada')
        first = cycle.entries[0].plan
        raw = ' '.join(map(str, first.calibration.encode(first.start)))
        self.request(f'QBEGIN {cycle.id} {len(cycle.entries)} {raw}', f'OK QBEGIN {cycle.id}')
        for entry in cycle.entries:
            self.upload(entry.tid, entry.plan, canceled)
        if canceled():
            raise InterruptedError('Precarga cancelada')
        self.request(f'QCOMMIT {cycle.id}', f'OK QCOMMIT {cycle.id}')

    def upload(self, tid, plan, canceled=lambda: False, *, program=False):
        if canceled():
            raise InterruptedError('Carga cancelada')
        self.completion = None
        count = len(plan.segments)
        if program:
            start = ' '.join(map(str, plan.calibration.encode(plan.start)))
            self.request(f'LBEGIN {tid} {count} {start}', f'OK LBEGIN {tid}')
        else:
            self.request(f'BEGIN {tid} {count}', f'OK BEGIN {tid}')
        # Ventana acotada a la capacidad del UART. Cada punto conserva su CRC
        # y confirmación. El búfer se ejecuta sólo tras COMMIT y START.
        batch_size = 16
        for offset in range(0, len(plan.segments), batch_size):
            if canceled():
                raise InterruptedError('Carga cancelada')
            batch = plan.segments[offset:offset+batch_size]
            data = bytearray()
            for i, segment in enumerate(batch, offset):
                values = ' '.join(map(str, segment.raw))
                data.extend(frame(f'P {tid} {i} {segment.ticks} {values}'))
            with self.request_lock:
                if canceled():
                    raise InterruptedError('Carga cancelada')
                self._write(data)
                for i in range(offset, offset+len(batch)):
                    self._expect(f'OK P {tid} {i}', .5)
        if canceled():
            raise InterruptedError('Carga cancelada')
        self.request(f'COMMIT {tid}', f'OK COMMIT {tid}')

    def start(self, tid):
        self.completion = None
        self.request(f'START {tid}', f'OK START {tid}')

    def close(self):
        self.closed = True
        # Termina la lectura con timeout antes de liberar el descriptor del puerto.
        self.reader.join(timeout=1.)
        if self._serial.is_open:
            self._serial.close()
