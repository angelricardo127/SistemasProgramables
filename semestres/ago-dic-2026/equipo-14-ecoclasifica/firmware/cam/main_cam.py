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

    time.sleep(2)
    gc.collect()

    resoluciones = {
        "QVGA": camera.FRAME_QVGA,
        "VGA": camera.FRAME_VGA,
        "SVGA": camera.FRAME_SVGA,
        "XGA": camera.FRAME_XGA,
        "SXGA": camera.FRAME_SXGA,
        "UXGA": camera.FRAME_UXGA,
    }

    resolucion = resoluciones.get(
        config.CAM_RESOLUCION,
        camera.FRAME_UXGA
    )

    camera.init(
        0,
        d0=4, d1=5, d2=18, d3=19,
        d4=36, d5=39, d6=34, d7=35,
        xclk=21,
        pclk=22,
        vsync=25,
        href=23,
        siod=26,
        sioc=27,
        pwdn=-1,
        reset=-1,
        format=camera.JPEG,
        framesize=resolucion,
        xclk_freq=camera.XCLK_10MHz,
        fb_location=camera.PSRAM
    )

    camera.quality(config.CAM_CALIDAD_JPEG)

    for _ in range(10):
        foto = camera.capture()
        del foto
        time.sleep_ms(100)

    gc.collect()
    print("Camara lista:", config.CAM_RESOLUCION,
          "calidad:", config.CAM_CALIDAD_JPEG,
          "reloj:", config.CAM_XCLK_MHZ, "MHz")


def tomar_foto():
    gc.collect()

    try:
        for _ in range(config.FRAMES_CALENTAMIENTO):
            foto = camera.capture()
            del foto
            time.sleep_ms(50)

        foto = camera.capture()
        return foto

    except Exception as e:
        print("Camara: error al capturar:", e)
        gc.collect()
        return None
