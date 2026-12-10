# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba9_barreras_monedas.py
# Objetivo: Ver qué barreras cruza cada moneda (para revisar la de $1), sin Wi-Fi.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import network, time
from machine import Pin, ADC

network.WLAN(network.STA_IF).active(False)   # GPIO 13, 14 y 26 son ADC2: no se leen con Wi-Fi
PINES = (13, 14, 26, 34)

print("Voltaje de cada barrera con el haz LIBRE (debe ser menos de 0.3 V):")
for i, n in enumerate(PINES):
    adc = ADC(Pin(n)); adc.atten(ADC.ATTN_11DB)
    v = sum(adc.read_uv() for _ in range(32)) / 32 / 1e6
    print("  barrera %d (GPIO %d): %.2f V %s" % (i, n, v, "OK" if v < 0.3 else "<- REVISAR LED / alineación"))

ev = []
def hacer(i):
    def h(p):
        ev.append((i, p.value(), time.ticks_us()))
    return h
pins = [Pin(n, Pin.IN) for n in PINES]
for i, p in enumerate(pins):
    p.irq(hacer(i), Pin.IRQ_RISING | Pin.IRQ_FALLING)

print("\nSuelta monedas RODANDO durante 40 s, una a la vez (espera 2 s entre cada una).")
print("Una de $1 debe cortar SOLO la barrera 0; $2 la 0 y la 1; $5 hasta la 2; $10 las 4.\n")
ini = [0] * 4
ultimo = 0
fin = time.ticks_add(time.ticks_ms(), 40000)
while time.ticks_diff(fin, time.ticks_ms()) > 0:
    while ev:
        i, v, t = ev.pop(0)
        if v:
            ini[i] = t
        elif ini[i]:
            if time.ticks_diff(t, ultimo) > 1000000:
                print("--- moneda nueva ---")
            ultimo = t
            print("  barrera %d: %d ms" % (i, time.ticks_diff(t, ini[i]) // 1000))
            ini[i] = 0
    time.sleep_ms(20)
for p in pins:
    p.irq(None)
print("fin")
