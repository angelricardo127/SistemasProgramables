# ============================================
# Proyecto:  EcoClasifica
# Archivo:   cam/camara.py
# Objetivo:  OV2640 en MicroPython: init QVGA JPEG, calentamiento de frames y captura.
# Equipo:    Franco Torres Rodríguez 23240410 / Tiquet Andrade Ariel Carolina 23241131
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================

import camera
import gc
import time
import config


def iniciar():
    try:
        camera.deinit()
    except Exception:
        pass
    time.sleep(1)
    gc.collect()
    camera.init(
        0,
        d0=4, d1=5, d2=18, d3=19, d4=36, d5=39, d6=34, d7=35,
        xclk=21, pclk=22, vsync=25, href=23, siod=26, sioc=27,
        pwdn=-1, reset=-1,
        format=camera.JPEG, framesize=camera.FRAME_QVGA,
        xclk_freq=camera.XCLK_20MHz, fb_location=camera.PSRAM,
    )
    camera.quality(12)
    for _ in range(10):  # descarta los primeros frames (igual que la práctica)
        camera.capture()
        time.sleep_ms(100)


def tomar_foto():
    """Descarta FRAMES_CALENTAMIENTO frames (autoexposición) y regresa el JPEG, o None."""
    try:
        for _ in range(config.FRAMES_CALENTAMIENTO):
            camera.capture()
            time.sleep_ms(50)
        return camera.capture()
    except Exception as e:
        print("Cámara: error al capturar:", e)
        return None
