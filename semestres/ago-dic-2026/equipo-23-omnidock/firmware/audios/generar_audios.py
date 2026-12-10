# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  generar_audios.py
# Objetivo: Script auxiliar (gTTS) para generar las voces MP3 del DFPlayer.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

from gtts import gTTS
import os
import time

audios = {
    1: "Moneda de un peso.",
    2: "Moneda de dos pesos.",
    3: "Moneda de cinco pesos.",
    4: "Moneda de diez pesos.",
    5: "Billete aceptado. Añadiendo al saldo.",
    6: "Billete no reconocido. Por favor, intente de nuevo.",
    7: "Acceso autorizado. Seguro liberado.",
    8: "Alerta. Acceso denegado.",
    9: "Billete de cincuenta pesos aceptado.",
    10: "Billete de cien pesos aceptado.",
    11: "Billete de doscientos pesos aceptado.",
    12: "Billete de quinientos pesos aceptado.",
    13: "Billete de veinte pesos aceptado.",
    14: "Acceso autorizado. Bóveda abierta. Ingresa en la página el dinero que retiraste.",
    # Piezas para decir cualquier monto: "Retiraste" + número + "pesos" (las arma mqtt_bridge.py)
    15: "Retiraste",
    16: "pesos.",
    17: "peso.",
    18: "mil",
    19: "cien",
    20: "ciento",
}
CENTENAS = ["doscientos", "trescientos", "cuatrocientos", "quinientos",
            "seiscientos", "setecientos", "ochocientos", "novecientos"]
for i, palabra in enumerate(CENTENAS):
    audios[21 + i] = palabra  # 21 = 200 ... 28 = 900

# 101 a 199 = los números 1 a 99. Siempre van antes de "pesos" o "mil": por eso "un" y "veintiún".
UNIDADES = ["", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
            "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete",
            "dieciocho", "diecinueve", "veinte", "veintiún", "veintidós", "veintitrés",
            "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"]
DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta",
           7: "setenta", 8: "ochenta", 9: "noventa"}
for n in range(1, 100):
    if n < 30:
        audios[100 + n] = UNIDADES[n]
    else:
        d, u = divmod(n, 10)
        audios[100 + n] = DECENAS[d] + (" y " + UNIDADES[u] if u else "")

# Los MP3 quedan en firmware/audios/mp3/: copia esa carpeta tal cual a la raíz de la microSD.
CARPETA_MP3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mp3")


def generar_mp3(solo_nuevos=False):
    os.makedirs(CARPETA_MP3, exist_ok=True)

    for numero, texto in audios.items():
        ruta = os.path.join(CARPETA_MP3, f"{numero:04d}.mp3")
        if solo_nuevos and os.path.exists(ruta) and os.path.getsize(ruta) > 0:
            continue
        nombre_archivo = os.path.join(CARPETA_MP3, f"{numero:04d}.mp3")
        for intento in range(3):  # Google a veces no contesta: se reintenta
            try:
                gTTS(text=texto, lang='es', tld='com.mx', timeout=15).save(nombre_archivo + ".tmp")
                os.replace(nombre_archivo + ".tmp", nombre_archivo)
                break
            except Exception as e:
                # con muchas peticiones seguidas Google deja de contestar un rato
                print(f"  reintento {intento + 1} de {numero:04d}.mp3 en 20 s: {e}")
                time.sleep(20)
        else:
            raise SystemExit(f"No se pudo generar {numero:04d}.mp3; revisa el internet y corre con --nuevos")
        print(f"Generado: {nombre_archivo} -> '{texto}'")
        time.sleep(1)

if __name__ == "__main__":
    print("Generando audios para DFPlayer Mini...")
    import sys
    generar_mp3(solo_nuevos="--nuevos" in sys.argv)
    print("¡Listo! Copia los archivos de la carpeta 'mp3' a tu tarjeta MicroSD.")