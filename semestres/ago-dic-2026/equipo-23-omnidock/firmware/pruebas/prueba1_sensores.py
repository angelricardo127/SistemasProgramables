# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba1_sensores.py
# Objetivo: Prueba 1: voltaje en vivo de todos los sensores (como un multímetro).
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
import network
from machine import ADC, Pin

# GPIO 13, 14 y 26 son del ADC2, que no se puede leer con el Wi-Fi prendido
network.WLAN(network.STA_IF).active(False)

# GPIO 13, 14, 26 y 34: barreras de monedas | 32: ranura de billetes | 15: puerta
SENSORES = (("$1  D13", 13), ("$2  D14", 14), ("$5  D26", 26), ("$10 D34", 34), ("billete D32", 32))
adcs = []
for nombre, n in SENSORES:
    a = ADC(Pin(n, Pin.IN))
    a.atten(ADC.ATTN_11DB)
    adcs.append(a)
puerta = Pin(15, Pin.IN, Pin.PULL_UP)

def volts(a):
    return sum(a.read() for _ in range(16)) * 3.3 / 4095 / 16

print("Monedas: libre < 0.3 V, tapado > 2.5 V | Billete: reposo ~1.4 V, con billete ~2.4 V")
print("Mueve los cables mientras corre: si un valor brinca, ahí hay un falso contacto.")
while True:
    linea = "  ".join("%s=%.2fV" % (SENSORES[k][0], volts(a)) for k, a in enumerate(adcs))
    print(linea, "  puerta:", "ABIERTA" if puerta.value() else "cerrada")
    time.sleep_ms(400)
