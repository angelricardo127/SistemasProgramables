# ============================================
# Proyecto:  cineSphere4D
# Archivo:   main.py
# Objetivo:  Arrancar el ESP32: comunicación (Bluetooth o WiFi), motor paso a paso y bucle de efectos
# Equipo:    Equipo 01
#            - Aguirre García Gabriel Enrique — 23240414
#            - Becerra Godinez Cristofer Haret — 23240370
#            - Ramos López Héctor Daniel — 23240423
# Materia:   Sistemas Programables — ISC TecNM León
# Semestre:  ago-dic-2026
# ============================================
#
# Comunicación según config.COMM_MODE:
#   "BLE"  -> Bluetooth con PIN (net/ble_server.py)        <- por defecto
#   "WIFI" -> red AP (net/wifi_ap.py) + HTTP (net/http_server.py)
# Ambos usan las mismas órdenes (commands.py).
# ESP32-CAM por UART2 (cam/cam_link.py) si config.CAM_ENABLED.
# Para después: net/wifi_sta.py y net/mqtt_client.py
#
try:
    import asyncio
except ImportError:
    import uasyncio as asyncio

import config
from commands import CommandHandler
from hal.actuators import Actuators
from hal.status_led import StatusLed
from sequencer import Sequencer


async def control_loop(sequencer):
    """Bucle principal: cada CONTROL_PERIOD_MS aplica la secuencia y guarda la posición del motor y del servo."""
    while True:
        try:
            sequencer.update()
            sequencer.act.save_position()       # recuerda dónde quedaron el motor y el servo
        except Exception as e:
            print("Error en el bucle de control:", e)
        await asyncio.sleep_ms(config.CONTROL_PERIOD_MS)


async def start_bluetooth(commands, led):
    """Modo BLE: crea el servidor Bluetooth con PIN, completa los datos de "status" y empieza a anunciarse."""
    from net.ble_server import BleServer
    server = BleServer(commands, led)
    commands.info.update({"device": "CineSphere ESP32", "mode": "BLE", "name": config.BLE_NAME,
                          "address": server.address})
    server.start()


async def start_wifi(commands, led):
    """Modo WIFI: levanta la red propia del ESP32 y arranca el servidor HTTP con las órdenes."""
    from net.http_server import HttpServer
    from net.wifi_ap import start_access_point
    ip = start_access_point()
    commands.info.update({"device": "CineSphere ESP32", "mode": "WIFI", "ssid": config.AP_SSID, "ip": ip})
    await HttpServer(commands, led).start()
    print("Servidor listo: http://%s/status" % ip)


async def main():
    """Arranque: crea LED, actuadores, secuenciador y cámara opcional, abre la comunicación y corre el bucle."""
    led = StatusLed()
    actuators = Actuators()
    actuators.all_off(servo_rest=False)     # el servo se queda donde estaba (posicion.json)
    sequencer = Sequencer(actuators)

    cam = None
    if config.CAM_ENABLED:
        try:
            from cam.cam_link import CamLink
            cam = CamLink()
            asyncio.create_task(cam.run())
        except Exception as e:
            print("ESP32-CAM no disponible:", e)

    commands = CommandHandler(sequencer, cam=cam)
    if config.COMM_MODE == "WIFI":
        await start_wifi(commands, led)
    else:
        await start_bluetooth(commands, led)     # el LED lo maneja net/ble_server.py
    if config.COMM_MODE == "WIFI":
        led.on()

    asyncio.create_task(actuators.stepper.run())
    await control_loop(sequencer)


try:
    asyncio.run(main())
finally:
    try:
        asyncio.new_event_loop()
    except Exception:
        pass
