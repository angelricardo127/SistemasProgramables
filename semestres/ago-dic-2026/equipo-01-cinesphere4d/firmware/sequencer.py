# ============================================
# Proyecto:  cineSphere4D
# Archivo:   sequencer.py
# Objetivo:  Ejecutar en el tiempo la secuencia de efectos recibida y aplicarla a los actuadores
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
#  Formato de un evento (lo envía la interfaz):
#    {"device": "FAN",      "dir": "LTR"|"RTL", "start": 1.0, "end": 3.0, "value": 0-100, "deg": 0-1200}
#    {"device": "SERVO",                        "start": 2.0, "end": 4.0, "value": 0-180}
#    {"device": "DIFFUSER", "id": 1-4,          "start": 0.5, "end": 2.5}
#
#  Reglas:
#   - FAN: el paso a paso gira "deg" grados en esa dirección (sin "deg", STEPPER_BLOCK_DEG) en lo que dura el bloque
#     (bloque corto = más rápido, sin pasar la velocidad máxima) y el MOSFET les da esa potencia.
#   - SERVO: va al ángulo del bloque y se queda ahí hasta el siguiente bloque.
#   - DIFFUSER: encendido solo mientras dura su bloque.
#
import time

DEVICES = ("FAN", "SERVO", "DIFFUSER")  # tipos de evento que entiende el secuenciador


def validate_event(ev):
    """Normaliza un evento; lanza ValueError si no es válido."""
    device = ev.get("device")
    if device not in DEVICES:
        raise ValueError("device inválido: %s" % device)
    start = float(ev.get("start", 0))
    end = float(ev.get("end", start))
    if end < start:
        raise ValueError("end < start")
    out = {"device": device, "start": start, "end": end}
    if device == "FAN":
        direction = ev.get("dir", "LTR")
        if direction not in ("LTR", "RTL"):
            raise ValueError("dir inválido: %s" % direction)
        out["dir"] = direction
        out["value"] = max(0, min(100, int(ev.get("value", 100))))
        deg = ev.get("deg")           # grados que gira el motor en esa dirección, opcional
        out["deg"] = None if deg is None else max(0.0, float(deg))
    elif device == "SERVO":
        out["value"] = max(0, min(180, int(ev.get("value", 90))))
    else:
        idx = int(ev.get("id", 1))
        if idx < 1 or idx > 4:
            raise ValueError("id de difusor inválido: %s" % idx)
        out["id"] = idx
    return out


class Sequencer:
    """Reproduce la línea de tiempo de efectos y las pruebas sueltas sobre los actuadores."""

    def __init__(self, actuators):
        """actuators: objeto Actuators (hal/actuators.py) que recibe los efectos."""
        self.act = actuators
        self.events = []
        self.duration = 0.0
        self.playing = False
        self.offset = 0.0        # segundo de la secuencia en el que se pulsó play
        self.t0 = 0              # ticks_ms del play
        self.tests = []          # [(ticks_ms_inicio, evento)]

    # ------------------------------------------------------------ comandos
    def load(self, data):
        """Carga una secuencia {"duration": s, "events": [...]}, la ordena por inicio y devuelve cuántos eventos tiene."""
        events = [validate_event(e) for e in data.get("events", [])]
        events.sort(key=lambda e: e["start"])
        self.events = events
        self.duration = float(data.get("duration", max([e["end"] for e in events] or [0])))
        return len(events)

    def play(self, from_seconds=0.0):
        """Empieza a reproducir desde el segundo from_seconds."""
        self.offset = max(0.0, float(from_seconds))
        self.t0 = time.ticks_ms()
        self.playing = True

    def pause(self):
        """Pausa en el segundo actual y apaga las salidas (el servo se queda en su ángulo)."""
        if self.playing:
            self.offset = self.current_time()
        self.playing = False
        self.act.all_off(servo_rest=False)

    def stop(self):
        """Detiene, regresa al segundo 0, cancela pruebas, apaga todo y estaciona el motor."""
        self.playing = False
        self.offset = 0.0
        self.tests = []
        self.act.all_off(servo_rest=True, home=True)

    def test(self, ev):
        """Ejecuta un evento suelto al instante, con la duración de su bloque."""
        ev = validate_event(ev)
        ev["end"] = ev["end"] - ev["start"]   # duración
        ev["start"] = 0.0
        self.tests.append((time.ticks_ms(), ev))

    # ------------------------------------------------------------ tiempo
    def current_time(self):
        """Segundo actual de la secuencia (el de la pausa si no se está reproduciendo)."""
        if not self.playing:
            return self.offset
        return self.offset + time.ticks_diff(time.ticks_ms(), self.t0) / 1000.0

    # ------------------------------------------------------------ bucle de control
    def update(self):
        """Se llama cada CONTROL_PERIOD_MS: calcula qué efectos están activos y los manda a los actuadores."""
        fan = None          # (dir, potencia, segundos que le quedan al bloque, id del bloque)
        servo = None        # ángulo
        diffusers = [False, False, False, False]

        if self.playing:
            t = self.current_time()
            if self.duration > 0 and t > self.duration:
                self.playing = False
                self.offset = 0.0
                self.act.all_off(servo_rest=False, home=True)
            else:
                for ev in self.events:
                    if ev["start"] > t:
                        break
                    if t < ev["end"]:
                        fan, servo = self._apply(ev, fan, servo, diffusers, ev["end"] - t, ev["start"])
                if servo is None:
                    servo = self._last_servo_angle(t)

        if self.tests:
            now = time.ticks_ms()
            alive = []
            for started, ev in self.tests:
                elapsed = time.ticks_diff(now, started) / 1000.0
                if elapsed < ev["end"]:
                    alive.append((started, ev))
                    fan, servo = self._apply(ev, fan, servo, diffusers, ev["end"] - elapsed, -started)
            self.tests = alive

        # Los actuadores guardan su estado y solo escriben en los pines si cambia
        if fan:
            self.act.set_fan_effect(fan[0], fan[1], fan[2], fan[3], fan[4])
        else:
            self.act.set_fan_effect(None, 0)
        self.act.humidifiers.set_all(diffusers)
        if servo is not None:
            self.act.servo.set_angle(servo)

    @staticmethod
    def _apply(ev, fan, servo, diffusers, remaining, key):
        """Suma un evento activo al estado de este ciclo; devuelve (fan, servo) actualizados."""
        device = ev["device"]
        if device == "FAN":
            fan = (ev["dir"], ev["value"], remaining, key, ev.get("deg"))
        elif device == "SERVO":
            servo = ev["value"]
        else:
            diffusers[ev["id"] - 1] = True
        return fan, servo

    def _last_servo_angle(self, t):
        """Ángulo del último bloque de servo que ya empezó (el servo se queda ahí hasta el siguiente)."""
        angle = None
        for ev in self.events:
            if ev["start"] > t:
                break
            if ev["device"] == "SERVO":
                angle = ev["value"]
        return angle

    def status(self):
        """Estado de la reproducción para la orden "status"."""
        return {
            "playing": self.playing,
            "time": round(self.current_time(), 2),
            "duration": self.duration,
            "events": len(self.events),
            "tests": len(self.tests),
        }
