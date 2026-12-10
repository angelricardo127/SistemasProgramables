# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba2_luz_blanca.py
# Objetivo: Prueba 2: prender y apagar los 3 LED blancos de la cámara (GPIO 23).
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from machine import Pin

try:
    import config
    EN_BAJO = getattr(config, "LUZ_ENCENDIDA_EN_BAJO", False)
except ImportError:
    EN_BAJO = False
luz_pin = Pin(23, Pin.OUT, value=1 if EN_BAJO else 0)
class _Luz:
    def value(self, v):
        luz_pin.value((0 if v else 1) if EN_BAJO else (1 if v else 0))
luz = _Luz()
print("Los LED blancos deben prender 2 s y apagarse 2 s, 5 veces.")
for i in range(5):
    luz.value(1)
    print(i + 1, "PRENDIDOS")
    time.sleep(2)
    luz.value(0)
    print(i + 1, "apagados")
    time.sleep(2)
print("Si no prendieron: 5 V -> 100 ohm -> positivos juntos; negativos juntos -> GPIO 23;")
print("y en config.py LUZ_ENCENDIDA_EN_BAJO = True.")
