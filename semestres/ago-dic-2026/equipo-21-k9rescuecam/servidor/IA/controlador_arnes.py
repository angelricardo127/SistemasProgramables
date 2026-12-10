# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo:   controlador_arnes.py
# Objetivo: Enviar comandos HTTP locales de respaldo hacia la ESP32 principal del arnés
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================

import requests


class ControladorArnes:
    def __init__(self, ip_principal):
        self.ip = ip_principal

    def enviar_comando(self, endpoint):
        url = f"http://{self.ip}/{endpoint}"
        try:
            respuesta = requests.get(url, timeout=2)
            if respuesta.status_code == 200:
                print(f"[✓] Hardware ESP32 ejecutó: {endpoint}")
                return True
        except Exception as e:
            print(f"[X] No se pudo enviar comando '{endpoint}' a la ESP32: {e}")
            return False