# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba4_billete.py
# Objetivo: Prueba 4: barrera de la ranura de billetes (GPIO 32), con y sin LED blancos.
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from machine import ADC, Pin

adc = ADC(Pin(32))
adc.atten(ADC.ATTN_11DB)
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

def medir(segundos):
    bajo, alto, t0 = 9.0, 0.0, time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < segundos * 1000:
        v = sum(adc.read() for _ in range(64)) * 3.3 / 4095 / 64
        bajo, alto = min(bajo, v), max(alto, v)
        time.sleep_ms(20)
    return bajo, alto

def paso(texto, prender):
    input(texto + "  -> Enter para medir")
    luz.value(1 if prender else 0)
    print("   midiendo 5 s con LED blancos", "PRENDIDOS" if prender else "apagados", "...")
    r = medir(5)
    luz.value(0)
    return r

a = paso("1) SIN billete.", False)
b = paso("2) SIN billete (los LED se prenden al dar Enter).", True)
c = paso("3) Mete un billete hasta que tope con la llanta y déjalo ahí.", False)
d = paso("4) Mismo billete (los LED se prenden al dar Enter).", True)
print("sin billete:          %.3f - %.3f V" % a)
print("sin billete + luz:    %.3f - %.3f V" % b)
print("con billete:          %.3f - %.3f V" % c)
print("con billete + luz:    %.3f - %.3f V" % d)
diferencia = c[0] - a[1]
print("Diferencia billete - reposo: %.3f V" % diferencia)
if diferencia >= 1.0:
    print("EXCELENTE. Pon en config.py: MARGEN_IR_BILLETE_V = %.2f" % (diferencia / 2))
elif diferencia >= 0.10:
    print("Sirve. Pon en config.py: MARGEN_IR_BILLETE_V = %.2f" % (diferencia / 2))
else:
    print("MUY POCA diferencia: el billete casi no tapa la luz.")
    print("LED IR con 1 kohm (no 100 ohm), receptor con 10 kohm (no 100 kohm) y un tubito negro al receptor.")
print("Mándale estos 5 renglones a Claude.")
