# MichiGate AI — Sistema Inteligente de Control de Acceso Felino

## Información del equipo
- **Equipo:** `equipo-05-michigate-ai`
- **Semestre:** `ago-dic-2026`
- **Integrantes:**
  - Ángel Ricardo Hernández Nava — `23240358`
  - Uriel Sebastián Herrera Hermosillo — `23240359`
- **Video demostración:** https://youtu.be/Wxtsijrmyqo?si=CmBahX_3Vx5Av03e

## Descripción general
**MichiGate AI** es un sistema IoT de control de acceso automatizado para mascotas que combina validación física por RFID y sensores de proximidad con visión artificial (YOLOv8) y notificaciones en aplicación móvil mediante comunicación MQTT.

## Estructura del repositorio
- `docs/`: Documentación técnica y reporte final en PDF.
- `firmware/`: Código MicroPython para ESP32-WROVER (`main.py`) y ESP32-DevKit (`esp32_devkit/main.py`).
- `hardware/`: Esquemas de conexión y documentación del circuito.
- `interfaz/`: Aplicación móvil en React Native / Expo (`App.js`, `index.js`, `package.json`).
- `media/`: Evidencias fotográficas y enlace al video de demostración.
- `servidor/`: Broker MQTT (`mosquitto.conf`) y módulo de visión artificial en Python (`ia/cam_mqtt.py`, `ia/detectar_gato.py`, `ia/recibir_frames.py`).

## Configuración y ejecución

### 1. Firmware (`firmware/`)
1. Abre `firmware/main.py` (ESP32-WROVER) y `firmware/esp32_devkit/main.py` (ESP32-DevKit) en **Thonny**.
2. Configura las constantes `WIFI_SSID`, `WIFI_PASS` y la IP del broker MQTT antes de cargar cada script en su placa.

### 2. Servidor MQTT e IA (`servidor/`)
1. Inicia el broker MQTT con `mosquitto -c servidor/mosquitto.conf -v`.
2. Instala dependencias con `pip install -r servidor/requirements.txt` y ejecuta `python servidor/ia/cam_mqtt.py`.

### 3. Interfaz móvil (`interfaz/`)
1. Entra a `interfaz/`, instala dependencias con `npm install` y levanta la aplicación con `npx expo start`.