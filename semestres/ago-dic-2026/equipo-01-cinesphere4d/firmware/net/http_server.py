# ============================================
# Proyecto:  cineSphere4D
# Archivo:   net/http_server.py
# Objetivo:  Servidor HTTP (asyncio) que recibe en JSON las órdenes de la interfaz (modo WIFI)
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
#  GET  /status     -> estado del ESP32
#  POST /sequence   -> carga la secuencia {"duration": s, "events": [...]}
#  POST /play       -> {"time": s} ejecuta la secuencia desde ese segundo
#  POST /pause      -> pausa y apaga ventiladores/difusores
#  POST /stop       -> detiene, apaga todo y servo a reposo
#  POST /test       -> ejecuta un evento suelto al instante
#
import json

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

import config

REASONS = {200: "OK", 400: "Bad Request", 404: "Not Found", 405: "Method Not Allowed", 500: "Internal Server Error"}  # texto de cada código HTTP que se usa
MAX_BODY = 32 * 1024  # bytes máximos del cuerpo de una petición (protege la RAM)


class HttpServer:
    """Servidor HTTP mínimo: cada ruta es una orden de commands.py y responde en JSON."""

    def __init__(self, commands, led=None):
        """commands: CommandHandler; led: StatusLed o None."""
        self.commands = commands      # CommandHandler (commands.py)
        self.led = led

    async def start(self):
        """Escucha en HTTP_PORT en todas las interfaces."""
        return await asyncio.start_server(self._handle, "0.0.0.0", config.HTTP_PORT)

    # ------------------------------------------------------------ conexión
    async def _handle(self, reader, writer):
        """Atiende una conexión: lee la petición y el cuerpo, ejecuta la orden y responde."""
        status, payload = 500, {"ok": False, "error": "error interno"}
        try:
            if self.led:
                self.led.off()
            request_line = await reader.readline()
            if not request_line:
                return
            parts = request_line.decode().split(" ")
            if len(parts) < 2:
                status, payload = 400, {"ok": False, "error": "petición inválida"}
            else:
                method, path = parts[0], parts[1].split("?")[0]
                length = 0
                while True:
                    header = await reader.readline()
                    if not header or header == b"\r\n":
                        break
                    name, _, value = header.decode().partition(":")
                    if name.strip().lower() == "content-length":
                        length = int(value.strip())
                if length > MAX_BODY:
                    status, payload = 400, {"ok": False, "error": "cuerpo demasiado grande"}
                else:
                    body = b""
                    while len(body) < length:
                        chunk = await reader.read(length - len(body))
                        if not chunk:
                            break
                        body += chunk
                    status, payload = self._route(method, path, body)
        except Exception as e:
            status, payload = 500, {"ok": False, "error": str(e)}
        finally:
            await self._respond(writer, status, payload)
            if self.led:
                self.led.on()

    async def _respond(self, writer, status, payload):
        """Escribe la respuesta HTTP en JSON y cierra la conexión."""
        try:
            data = json.dumps(payload).encode()
            head = ("HTTP/1.1 %d %s\r\n"
                    "Content-Type: application/json\r\n"
                    "Content-Length: %d\r\n"
                    "Access-Control-Allow-Origin: *\r\n"
                    "Connection: close\r\n\r\n") % (status, REASONS.get(status, "OK"), len(data))
            writer.write(head.encode())
            writer.write(data)
            await writer.drain()
        except Exception:
            pass
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass

    # ------------------------------------------------------------ rutas
    def _route(self, method, path, body):
        """Convierte la ruta en orden: GET / o /status da el estado; el resto requiere POST con JSON."""
        if path in ("/", "/status"):
            return self.commands.handle("status", None)

        if method != "POST":
            return 405, {"ok": False, "error": "usa POST para %s" % path}

        try:
            data = json.loads(body.decode()) if body else {}
        except ValueError:
            return 400, {"ok": False, "error": "JSON inválido"}

        return self.commands.handle(path.lstrip("/"), data)
