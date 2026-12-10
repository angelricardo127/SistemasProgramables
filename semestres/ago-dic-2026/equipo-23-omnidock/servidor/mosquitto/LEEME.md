# 🔒 Broker Mosquitto con contraseña

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `LEEME.md`  
> **Objetivo:** Configuración del broker Mosquitto con usuario y contraseña.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

Sin contraseña, **cualquier persona conectada a tu Wi-Fi** puede publicar `OPEN` en `omnidock/actuador/puerta/cmd` y abrir la bóveda. Con estos pasos solo entran los dispositivos que tengan el usuario y la contraseña.

## 1. Crear el usuario (una sola vez)
Abre una terminal en esta carpeta (`servidor/mosquitto`) y corre:

```bash
mosquitto_passwd -c passwd omnidock
```

Te pide la contraseña dos veces. Se crea el archivo `passwd`, que Git ignora: **no lo subas**.

## 2. Arrancar el broker con esta configuración
Detén el Mosquitto que tengas corriendo (en Windows, el servicio "Mosquitto Broker") y arráncalo desde esta carpeta:

```bash
mosquitto -c omnidock.conf -v
```

## 3. Poner el usuario en cada parte
- **ESP32 y ESP32-CAM:** en `firmware/config.py`, cambia `MQTT_USER = "omnidock"` y `MQTT_PASS = "tu contraseña"`. Copia `config.py` a las dos placas.
- **Servidor Python:** antes de `python mqtt_bridge.py`, define las variables en la misma terminal:
  - PowerShell:

    ```powershell
    $env:OMNIDOCK_MQTT_USER = "omnidock"; $env:OMNIDOCK_MQTT_PASS = "tu contraseña"
    ```

  - CMD:

    ```bat
    set OMNIDOCK_MQTT_USER=omnidock && set OMNIDOCK_MQTT_PASS=tu contraseña
    ```

- **Panel web:** escribe el usuario y la contraseña junto al campo del broker antes de pulsar **Conectar**.

Si algo no conecta, el broker con `-v` muestra en la terminal qué cliente fue rechazado y por qué.
