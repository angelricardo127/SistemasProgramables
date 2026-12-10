# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo: cam_app.py
# Objetivo: Conectar la ESP32-CAM a Wi-Fi y servir capturas JPEG mediante un servidor HTTP en /foto
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================

import network
import socket
import time
import camera
from machine import Pin

try:
    from config import SSID, PASSWORD
except ImportError:
    SSID = "TU_RED"
    PASSWORD = "TU_CONTRASEÑA_RED"

flash = Pin(4, Pin.OUT)
flash.value(0)


def _conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(False)
    time.sleep(0.5)
    wlan.active(True)

    try:
        if hasattr(wlan, "PM_NONE"):
            wlan.config(pm=wlan.PM_NONE)
    except Exception:
        pass

    wlan.connect(SSID, PASSWORD)
    print("Conectando ESP32-CAM a Wi-Fi...")
    while not wlan.isconnected():
        time.sleep(0.5)

    return wlan, wlan.ifconfig()[0]


def _iniciar_camara():
    try:
        camera.deinit()
    except Exception:
        pass

    cam_ok = camera.init(
        0,
        format=camera.JPEG,
        fb_location=camera.PSRAM,
    )

    if not cam_ok:
        print("Error al inicializar la cámara. Revisa PSRAM y cinta.")
        return False

    camera.framesize(camera.FRAME_QVGA)
    camera.quality(15)
    return True


def _capturar_con_reintento():
    for _ in range(3):
        buf = camera.capture()
        if buf:
            return buf
        time.sleep_ms(40)
    return None


def iniciar():
    wlan, ip_cam = _conectar_wifi()
    print(f"ESP32-CAM lista en: http://{ip_cam}:8080/foto")

    _iniciar_camara()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 8080))
    srv.listen(5)
    srv.settimeout(0.5)

    print("Esperando peticiones en /foto ...")

    while True:
        try:
            if not wlan.isconnected():
                wlan, _ = _conectar_wifi()

            conn, _ = srv.accept()
            conn.settimeout(2.0)
            req = conn.recv(1024).decode("utf-8", "ignore")

            if "/foto" in req:
                buf = _capturar_con_reintento()
                if buf:
                    header = (
                        "HTTP/1.1 200 OK\r\n"
                        "Access-Control-Allow-Origin: *\r\n"
                        "Content-Type: image/jpeg\r\n"
                        f"Content-Length: {len(buf)}\r\n"
                        "Connection: close\r\n\r\n"
                    )
                    conn.sendall(header.encode("utf-8"))
                    conn.sendall(buf)
                else:
                    conn.sendall(
                        b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\nSin frame"
                    )
            else:
                conn.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\nESP32-CAM activa"
                )

            conn.close()
        except OSError:
            pass
        except Exception as e:
            print("Error en petición:", e)
            try:
                conn.close()
            except Exception:
                pass
