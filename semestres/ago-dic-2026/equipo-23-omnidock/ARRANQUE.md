# Cómo arrancar OmniDock

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `ARRANQUE.md`  
> **Objetivo:** Encender todo el proyecto, en casa o en la escuela.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

## 1. Una sola vez: redes en `config.py`

Copia `firmware/config.example.py` como `firmware/config.py` y pon tus redes. La primera es la **zona móvil** de la laptop, con broker `192.168.137.1`. Sube ese `config.py` a las **dos** placas (ESP32 principal y ESP32-S3 CAM).

`config.py` está ignorado por Git: los nombres y contraseñas de las redes nunca se suben al repositorio.

## 2. Laptop: zona con cobertura inalámbrica móvil

La laptop crea su propia red Wi-Fi y en ella siempre tiene la IP **192.168.137.1**, que es donde las ESP32 buscan el broker. Así no importa en qué red estés.

En **Configuración → Red e Internet → Zona con cobertura inalámbrica móvil**:
1. En **Propiedades → Editar**, pon el mismo nombre y contraseña que en `config.py` y la banda **2.4 GHz**. Las ESP32 no ven redes de 5 GHz.
2. **Desactiva "Ahorro de energía"**. Si no, Windows apaga la red cuando no hay nadie conectado.

`iniciar.ps1` la enciende sola si está apagada.

Si la laptop también saca internet de otra red, que sea de **2.4 GHz** o por **cable**. Con una red de 5 GHz la antena alterna entre bandas y la cámara manda las fotos lentas o incompletas. Sin internet todo funciona igual, solo que sin Firebase (ver paso 4).

Mosquitto arranca solo como servicio de Windows.

## 3. Encender el circuito

| Fuente | Alimenta |
|---|---|
| Cargador de 5 V / 3 A | Todo el circuito (motor, servo, LED blancos, DFPlayer) y la ESP32 principal por VIN. Los 3.3 V salen del pin 3V3 de la ESP32. |
| Eliminador de 9 V con la MB102 (jumper en 5 V) | Solo la ESP32-S3 CAM, sin tarjeta SD |

- **Todas las tierras (GND) unidas.**
- **Nunca unas los +5 V** de las dos fuentes.

Detalle de cada conexión: [`hardware/esquematico.png`](hardware/esquematico.png).

Espera unos 20 segundos: las dos placas se conectan solas a la zona móvil.

## 4. Arrancar el servidor y el dashboard

**Doble clic en `INICIAR_OMNIDOCK.bat`** (en la carpeta del proyecto). O en PowerShell, dentro de la carpeta `servidor`:

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
```

El script:
1. revisa que Mosquitto esté corriendo y enciende la zona móvil si estaba apagada;
2. busca la cámara en la red (hasta 40 s, mientras las placas se conectan) y le pasa su IP al servidor;
3. cierra cualquier servidor anterior que siguiera abierto (dos a la vez se pisan el saldo);
4. abre el dashboard (`interfaz/index.html`) en el navegador;
5. arranca `mqtt_bridge.py`, con la IA y Firebase.

Al conectarse, el dashboard muestra el saldo guardado y la etiqueta **"Firebase: Sincronizado OK"**. Mientras el servidor no arranca dice "$0" y "Firebase: Local": es solo el valor inicial de la página.

![Dashboard funcionando](media/dashboard/dashboard_en_vivo.png)

Sin internet (el saldo se guarda en el respaldo local):

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1 -SinFirebase
```

Solo para ver en qué IP está la cámara:

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1 -SoloBuscar
```

## 5. Si algo no funciona

| Síntoma | Qué revisar |
|---|---|
| "No encontré la cámara" | Que tenga su LED encendido y su propia fuente. Desconéctala, vuelve a conectarla y corre el script con `-SoloBuscar`. Si con el USB de la laptop sí aparece, es su alimentación. |
| Cada billete se devuelve con "Cámara sin conexión" | La cámara cambió de IP o se apagó. Detén el servidor (Ctrl+C) y vuelve a correr `iniciar.ps1`. |
| El dashboard dice "Conectando…" | Que Mosquitto esté corriendo; recarga la página (F5). |
| "Alerta: Firebase Caído" con internet | La llave de `servidor/credenciales_firebase.json` ya no vale: en Firebase → Configuración del proyecto → Cuentas de servicio → **Generar nueva clave privada**, y reemplaza el archivo. |
| La ESP32 principal no aparece | Pudo conectarse a una red de respaldo de `config.py` en vez de la zona móvil: apaga esa red o presiona **EN**. |
| La ESP32 no hace nada | Que la zona móvil esté encendida. Presiona **EN** en la ESP32. |
| La ESP32 se reinicia sola (los LED blancos parpadean) | Le falta voltaje: debe recibir 4.8 V o más en VIN con el motor girando. |
| La IA rechaza billetes buenos | Que la cámara no se haya movido. Si cambió de ángulo, hay que repetir las fotos y entrenar ([`servidor/ia/LEEME.md`](servidor/ia/LEEME.md)). |

## 6. Apagar

1. Ctrl+C en la ventana del servidor.
2. Desconecta las fuentes del circuito.
