# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba3_monedas.py
# Objetivo: Probar las 4 barreras infrarrojas sin Wi-Fi ni MQTT.
#           Ábrelo en Thonny y córrelo con F5; se detiene con Stop (Ctrl+F2).
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from hal.dispositivos import RampaBarreras

try:
    import config
    ESPERA = getattr(config, "ESPERA_MONEDA_MS", 500)
except ImportError:
    ESPERA = 500
rampa = RampaBarreras((13, 14, 26, 34), espera_ms=ESPERA)  # igual que main.py
anterior = None
print("0 = haz libre, 1 = haz cortado. Tapa cada barrera o suelta monedas.")
while True:
    estado = [1 if rampa.leer(i) else 0 for i in range(4)]
    if estado != anterior:
        anterior = estado
        print("barreras 0-3 (antes de $1, entre $1-$2, $2-$5, $5-$10):", estado)
    valor = rampa.leer_moneda()
    if valor:
        print(">>> MONEDA DE $", valor)
    time.sleep_ms(5)
