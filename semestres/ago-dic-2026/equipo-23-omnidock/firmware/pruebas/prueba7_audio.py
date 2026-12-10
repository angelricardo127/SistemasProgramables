# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba7_audio.py
# Objetivo: Prueba 7: DFPlayer Mini (TX=27 con 1 kohm, RX=25) y bocina.
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from hal.dispositivos import ReproductorDFPlayer

audio = ReproductorDFPlayer(uart_id=1, tx_pin=27, rx_pin=25)
time.sleep(1)               # el DFPlayer tarda en arrancar: si no, ignora el volumen
audio.definir_volumen(30)   # máximo
time.sleep_ms(200)
audio.definir_volumen(30)
for pista in range(1, 14):
    print("Pista", pista, "(/mp3/%04d.mp3)" % pista)
    audio.reproducir_pista(pista)
    time.sleep(3)
print("Si no sonó nada: VCC a 5 V, GND, 1 kohm de D27 a RX (pin 2), bocina en pines 6 y 8,")
print("y en la microSD la carpeta mp3 con 0001.mp3 ... 0013.mp3.")
