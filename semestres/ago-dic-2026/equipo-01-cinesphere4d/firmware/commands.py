# ============================================
# Proyecto:  cineSphere4D
# Archivo:   commands.py
# Objetivo:  Atender las órdenes de la interfaz (estado, secuencia, play, pausa, stop, prueba) sin importar si llegan por Bluetooth o WiFi
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
#  Órdenes (las mismas por HTTP y por Bluetooth):
#    status    -> estado del ESP32
#    sequence  -> carga la secuencia {"duration": s, "events": [...]}
#    play      -> {"time": s} ejecuta la secuencia desde ese segundo
#    pause     -> pausa y apaga ventiladores/difusores
#    stop      -> detiene, apaga todo y servo a reposo
#    test      -> ejecuta un evento suelto al instante
#    cam_wifi  -> {"ssid": "...", "password": "..."} manda la red WiFi a la ESP32-CAM por UART
#    cam_status-> pide a la ESP32-CAM su estado (WiFi, IP) y devuelve el último conocido
#    diffuser_sync -> {"id": 1-4, "on": true|false} corrige cómo cree el ESP32 que está un humidificador
#                     (sin mandarle pulso), por si quedó al revés
#
COMMANDS = ("status", "sequence", "play", "pause", "stop", "test", "cam_wifi", "cam_status", "diffuser_sync")  # órdenes que acepta handle()


class CommandHandler:
    """Traduce cada orden de la interfaz en llamadas al secuenciador y a la cámara."""

    def __init__(self, sequencer, info=None, cam=None):
        """sequencer: Sequencer; info: datos fijos de "status"; cam: CamLink o None."""
        self.seq = sequencer
        self.info = info or {}      # datos fijos para "status" (dispositivo, modo, etc.)
        self.cam = cam              # CamLink (cam/cam_link.py) o None si no hay cámara

    def handle(self, cmd, data):
        """Devuelve (código, respuesta): 200 bien, 400 orden inválida, 404 orden desconocida."""
        data = data or {}
        try:
            if cmd == "status":
                return 200, self.status()
            if cmd == "sequence":
                count = self.seq.load(data)
                print("Secuencia cargada: %d eventos" % count)
                return 200, {"ok": True, "events": count}
            if cmd == "play":
                self.seq.play(data.get("time", 0))
                return 200, {"ok": True, "time": self.seq.current_time()}
            if cmd == "pause":
                self.seq.pause()
                return 200, {"ok": True}
            if cmd == "stop":
                self.seq.stop()
                return 200, {"ok": True}
            if cmd == "test":
                self.seq.test(data)
                return 200, {"ok": True}
            if cmd == "diffuser_sync":
                idx = int(data.get("id", 0))
                if not 1 <= idx <= 4:
                    return 400, {"ok": False, "error": "id de difusor inválido"}
                self.seq.act.humidifiers.resync(idx - 1, bool(data.get("on", False)))
                return 200, {"ok": True}
            if cmd == "cam_wifi":
                return self.cam_wifi(data)
            if cmd == "cam_status":
                if not self.cam:
                    return 400, {"ok": False, "error": "la cámara está desactivada (CAM_ENABLED)"}
                self.cam.request_status()
                result = {"ok": True}
                result.update(self.cam.info())
                return 200, result
        except (ValueError, TypeError, KeyError) as e:
            return 400, {"ok": False, "error": str(e)}
        return 404, {"ok": False, "error": "orden desconocida: %s" % cmd}

    def cam_wifi(self, data):
        """Valida la red recibida (SSID máx. 32, contraseña 8-64) y la manda a la ESP32-CAM por UART."""
        if not self.cam:
            return 400, {"ok": False, "error": "la cámara está desactivada (CAM_ENABLED)"}
        ssid = str(data.get("ssid", "")).strip()
        password = str(data.get("password", ""))
        if len(ssid) > 32:
            return 400, {"ok": False, "error": "el nombre de la red es muy largo (máx. 32)"}
        if password and not 8 <= len(password) <= 64:
            return 400, {"ok": False, "error": "la contraseña WiFi debe tener de 8 a 64 caracteres"}
        self.cam.set_wifi(ssid, password)
        return 200, {"ok": True, "cam_ssid": ssid, "cam_link": self.cam.linked()}

    def status(self):
        """Arma la respuesta de "status": datos fijos, reproducción, salidas y cámara."""
        status = {"ok": True}
        status.update(self.info)
        status.update(self.seq.status())
        status["outputs"] = self.seq.act.snapshot()
        if self.cam:
            status.update(self.cam.info())
        return status
