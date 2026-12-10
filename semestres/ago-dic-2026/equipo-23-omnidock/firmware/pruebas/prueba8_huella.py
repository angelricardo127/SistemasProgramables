# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  prueba8_huella.py
# Objetivo: Guardar y probar huellas desde Thonny (F5), sin Wi-Fi ni MQTT.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================
import time
from hal.dispositivos import LectorHuellaAS608

lector = LectorHuellaAS608()
if not lector.conectado():
    print("El lector no responde. Revisa V a 3.3 V, GND, TX->D4 y RX->D5.")
else:
    dato = input("Número de usuario para guardar, 1 a 99 (Enter = solo probar): ").strip()
    if dato:
        lector.registrar_huella(int(dato))
    print("Prueba: pon un dedo. Se detiene con Stop.")
    while True:
        r = lector.verificar_dedo()
        if r is not None:
            print("DENEGADO" if r < 0 else "ACCESO, ID " + str(r))
        time.sleep_ms(200)
