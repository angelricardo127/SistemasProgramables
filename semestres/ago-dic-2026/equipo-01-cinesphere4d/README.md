# CineSphere 4D

**Materia:** Sistemas Programables · Ingeniería en Sistemas Computacionales · TecNM campus León · ago-dic 2026
**Equipo 01:**

| Integrante | No. de control |
|---|---|
| Aguirre García Gabriel Enrique | 23240414 |
| Becerra Godinez Cristofer Haret | 23240370 |
| Ramos López Héctor Daniel | 23240423 |

**Video de demostración (YouTube, 5:56):** https://youtu.be/OZ1dtufWd1c

**Reporte final (PDF):** [docs/reporte_final.pdf](docs/reporte_final.pdf)

---

## 1. Descripción

CineSphere 4D es un producto diseñado para simular de forma casera los efectos que ofrece la experiencia de un
cine 4D mientras se reproduce un video. Mientras corre el video, el dispositivo acompaña las escenas con efectos físicos:

- **Aromas y humo**: 4 humidificadores ultrasónicos ACEBOTT (1 = cítrico, 2 = mar, 3 y 4 = humo/viento).
- **Viento**: 2 ventiladores de 12 V montados sobre un anillo que gira con un motor paso a paso.
- **Dirección de los difusores**: un servo MG995.

Los efectos se programan en una **línea de tiempo** sobre el video (interfaz JavaFX) o los activa sola una **IA** que
observa la escena con una cámara y la clasifica (CLIP) en cítrico, mar o humo/viento. La cámara es la **ESP32-CAM**
(por USB o stream WiFi); como alternativa se usa una **webcam USB** en la PC (en la demostración final se usó una
webcam Logitech porque la ESP32-CAM tuvo fallos de último momento). Los presets, el historial de la IA y los eventos
se guardan en **Firebase Realtime Database**.

## 2. Arquitectura

```
PC: Interfaz JavaFX ──Bluetooth (BLE + PIN)──▶ ESP32 (MicroPython) ──▶ humidificadores, ventiladores, motor, servo
         │  ▲                                    │ UART2 (115200)
         │  └── video + IA ◀── servidor/ia (Python, CLIP) ◀─┬─ USB/WiFi ── ESP32-CAM
         │                                                  └─ USB ─────── webcam USB (alternativa)
         └──────────┬──────────────────────────┘
                    ▼
        Firebase Realtime Database (presets, historial de la IA, eventos)  ◀── servidor/mqtt_bridge.py
```

| Capa | Dónde | Qué hace |
|---|---|---|
| Firmware | `firmware/` (ESP32, MicroPython 1.28) | recibe órdenes JSON por BLE (o WiFi/HTTP), ejecuta la línea de tiempo y maneja los actuadores a través de la HAL (`firmware/hal/`) |
| Firmware cámara | `firmware/esp32cam/` (ESP32-CAM) | toma fotos JPEG y las manda por USB o por WiFi (`/stream`); recibe su red WiFi del ESP32 por UART |
| Servidor (PC) | `servidor/` (Python) | IA de escenas (`ia/deteccion_efectos.py`, `ia/clasificador.py`) y puente a la nube (`mqtt_bridge.py`) |
| Interfaz (PC) | `interfaz/` (JavaFX, Maven) | línea de tiempo, video, conexión BLE, prueba de cámara, presets |
| Nube | `firebase/` | reglas (`reglas.json`) y esquema de datos (`esquema.md`) |
| Hardware | `hardware/` | esquemático, STL de las 15 camas de impresión y carcasa completa |

### Estructura del repositorio

```
equipo-01-cinesphere4d/
├── firmware/              ESP32 (MicroPython): se sube a la placa con mpremote
│   ├── main.py            arranque: Bluetooth "CineSphere" con PIN, paso a paso y bucle de efectos
│   ├── config.py          pines y parámetros (único archivo a editar)
│   ├── commands.py        órdenes JSON compartidas (BLE y WiFi)
│   ├── sequencer.py       ejecuta la secuencia de la línea de tiempo
│   ├── hal/               controladores: humidificadores, ventiladores, paso a paso, servo, LED
│   ├── net/               Bluetooth (ble_server), WiFi/HTTP de respaldo, cliente MQTT
│   ├── cam/               enlace UART con la ESP32-CAM (cam_link)
│   └── esp32cam/          programa de la ESP32-CAM (se sube a la cámara, no al ESP32)
├── servidor/              programas de la PC en Python
│   ├── ia/                IA de escenas: deteccion_efectos.py, clasificador.py (CLIP), lectores de video
│   ├── mqtt_bridge.py     puente a Firebase (sube las detecciones de la IA)
│   ├── verificar_dependencias.py   revisa librerías y modelos (lo usa interfaz/instalar.bat)
│   └── requirements.txt   dependencias de Python
├── interfaz/              aplicación JavaFX (Maven): instalar.bat, iniciar.bat
├── firebase/              reglas.json, esquema.md, config_ejemplo.json
├── hardware/              esquematico.png, carcasa.stl, Cama01..Cama15 (STL), visores 3D
├── media/                 fotos del prototipo final
├── docs/                  reporte_final.pdf, guía de Firebase, evidencias (capturas y pruebas)
└── README.md
```

## 3. Componentes y costos

> Precios **aproximados** en pesos mexicanos (tiendas en línea y de electrónica en León, nov 2026). El repositorio no
> guarda tickets de compra, así que son de referencia.

| # | Componente | Cant. | Uso | Precio unit. (MXN) | Subtotal (MXN) |
|---|---|---:|---|---:|---:|
| 1 | ESP32 DevKit (ESP32-D0WD-V3, WiFi + BLE) | 1 | controlador principal | 180 | 180 |
| 2 | Freenove ESP32-WROVER-DEV + cámara OV3660 (ESP32-CAM) | 1 | cámara para la IA | 380 | 380 |
| 3 | Webcam USB Logitech (alternativa a la ESP32-CAM) | 1 | cámara de la demostración final | 700 | 700 |
| 4 | Humidificador ultrasónico ACEBOTT 5 V | 4 | aromas y humo | 95 | 380 |
| 5 | Ventilador 12 V 80 mm | 2 | viento | 70 | 140 |
| 6 | Módulo MOSFET AOD4184 | 1 | PWM de los ventiladores | 45 | 45 |
| 7 | Motor paso a paso 28BYJ-48 + driver ULN2003 | 1 | gira el anillo de los ventiladores | 75 | 75 |
| 8 | Servo MG995 | 1 | orienta los difusores | 160 | 160 |
| 9 | Fuente 12 V (Radox) | 1 | alimentación | 250 | 250 |
| 10 | Convertidor reductor XL4016 | 1 | 12 V → 5 V | 120 | 120 |
| 11 | Placa fenólica, borneras, cables Dupont, conectores | 1 lote | conexiones | 150 | 150 |
| 12 | Engranes guía y piñón (comprados) | 1 lote | transmisión del anillo | 120 | 120 |
| 13 | Filamento PLA (~1.7 kg) | 2 rollos | carcasa impresa en 3D (15 camas) | 380 | 760 |
| 14 | Tornillería M3/M4, tuercas, arandelas, separadores | 1 lote | ensamble | 180 | 180 |
| | **Total aproximado** | | | | **≈ 3,640** |

## 4. Tabla HAL (pines)

ESP32 clásico con MicroPython 1.28. Todos los valores salen de [`firmware/config.py`](firmware/config.py).

| Dispositivo | Módulo HAL | Pin(es) ESP32 | Señal | Notas |
|---|---|---|---|---|
| Humidificador 1 (cítrico) | `hal/humidifiers.py` | GPIO23 | digital, **activo en bajo** | directo al pin S del ACEBOTT (sin MOSFET) |
| Humidificador 2 (mar) | `hal/humidifiers.py` | GPIO22 | digital, activo en bajo | |
| Humidificador 3 (humo/viento) | `hal/humidifiers.py` | GPIO33 | digital, activo en bajo | |
| Humidificador 4 (humo/viento) | `hal/humidifiers.py` | GPIO25 | digital, activo en bajo | |
| Ventiladores (2 en paralelo) | `hal/fans.py` | GPIO26 | PWM 1000 Hz | al PWM+ del MOSFET AOD4184 |
| Motor 28BYJ-48 (ULN2003) | `hal/stepper.py` | GPIO13, 12, 14, 27 | IN1, IN2, IN3, IN4 | se mueve junto con los ventiladores |
| Servo MG995 | `hal/servo.py` | GPIO21 | PWM 50 Hz | pulso 500–2700 µs |
| LED de estado | `hal/status_led.py` | GPIO2 | digital | parpadea esperando conexión, fijo conectado |
| ESP32-CAM (UART2 TX) | `cam/cam_link.py` | GPIO17 → IO33 de la CAM | UART 115200 | más GND común |
| ESP32-CAM (UART2 RX) | `cam/cam_link.py` | GPIO16 ← IO32 de la CAM | UART 115200 | |
| Webcam USB (alternativa) | `servidor/ia/fuente_video.py` | USB de la PC | video | no pasa por el ESP32 |

## 5. Comunicación y tópicos MQTT

**Transporte actual:** la interfaz habla con el ESP32 por **Bluetooth LE** (dispositivo `CineSphere`, PIN en
`config.py`). Como respaldo existe el modo WiFi (red propia `CineSphere` y HTTP en `http://192.168.4.1`). Las órdenes
son las mismas en ambos: `status`, `sequence`, `play`, `pause`, `stop`, `test`, `cam_wifi`, `cam_status`,
`diffuser_sync` ([`firmware/commands.py`](firmware/commands.py)).

**Tópicos MQTT** (cliente en [`firmware/net/mqtt_client.py`](firmware/net/mqtt_client.py), broker en `config.py`,
puerto 1883). El cliente está listo pero no se activa en `main.py`, porque el prototipo final usa BLE:

| Tópico | Sentido | Contenido (JSON) |
|---|---|---|
| `cinesphere/cmd` | PC → ESP32 (suscripción) | una orden, p. ej. `{"cmd": "test", "data": {"device": "DIFFUSER", "id": 1, "start": 0, "end": 2}}` |
| `cinesphere/status` | ESP32 → PC (publicación) | estado: reproducción, salidas de cada actuador, cámara |

**Puente a la nube** ([`servidor/mqtt_bridge.py`](servidor/mqtt_bridge.py)): sube a Firebase Realtime Database.

| Ruta en Firebase | Quién escribe | Contenido |
|---|---|---|
| `ia/detecciones/<clave>` | `mqtt_bridge.py` | cada cambio de escena: escena, confianza, probabilidades, origen del video |
| `estado_actual/ia` | `mqtt_bridge.py` | última lectura de la IA (cada 2 s como máximo) |
| `estado_actual/actuadores/<dispositivo>` | interfaz | humidificador_1…4, ventiladores, motor, servo |
| `presets/<id>` | interfaz | líneas de tiempo guardadas |
| `historial_ia/<sesión>/<clave>` | interfaz | lo que detectó la IA y lo que activó |
| `eventos/<día>/<clave>` | interfaz y servidor | enviar, reproducir, pausa, detener, prueba, IA |

Esquema completo: [firebase/esquema.md](firebase/esquema.md). Configuración: [docs/firebase_guia.md](docs/firebase_guia.md).

## 6. Unidades y rangos

| Magnitud | Unidad | Rango | Origen |
|---|---|---|---|
| Potencia de ventiladores | % | 0–100 (PWM a 1000 Hz) | `value` del evento `FAN` |
| Giro del motor paso a paso | grados | 0–1200 (0 = punta izquierda, 1200 = punta derecha) | `deg` del evento `FAN` |
| Velocidad máxima del motor | °/s | ≈ 210 (0.55 ms por paso, 2048 pasos = 1 vuelta) | `STEPPER_STEP_MS` |
| Dirección del motor | — | `LTR` (izq → der) o `RTL` (der → izq) | `dir` del evento `FAN` |
| Ángulo del servo | grados | 0–180 (reposo 90) | `value` del evento `SERVO` |
| Pulso del servo | µs | 500–2700 a 50 Hz | `SERVO_MIN_US`, `SERVO_MAX_US` |
| Humidificador | id / estado | id 1–4, encendido o apagado | evento `DIFFUSER` |
| Tiempo de un bloque | s | `start` ≥ 0, `end` ≥ `start` | línea de tiempo |
| Ciclo de control | ms | 20 | `CONTROL_PERIOD_MS` |
| Confianza de la IA | fracción | 0–1 | `ia/detecciones` |
| Resolución de la cámara | px | 240 × 176 (JPEG calidad 35) | `firmware/esp32cam/config.py` |
| UART ESP32 ↔ CAM | baudios | 115200 | `CAM_BAUDRATE` |
| Marcas de tiempo en Firebase | ms | desde 1970 (UTC) | campo `t` |

## 7. Hardware, fotos y diagrama de conexiones

**Diagrama de conexiones:** [hardware/esquematico.png](hardware/esquematico.png) (versión interactiva:
[hardware/Esquematico CineSphere.html](hardware/Esquematico%20CineSphere.html)).

![Diagrama de conexiones](hardware/esquematico.png)

**Prototipo final:**

| Armado | Funcionando con la laptop |
|---|---|
| ![Prototipo armado](media/prototipo_armado.jpg) | ![Prototipo con la laptop](media/prototipo_con_laptop.jpg) |

Capturas de la interfaz y de Firebase: [docs/evidencias/](docs/evidencias/).

**Modelos 3D:** [hardware/carcasa.stl](hardware/carcasa.stl) (ensamble completo), piezas para imprimir
`hardware/Cama01…Cama15_*.stl` (una pieza por cama de 250 × 250 mm), visores
[Modelo Completo](hardware/Modelo%20Completo%20CineSpherere.html) y [Modelo Separado](hardware/Modelo%20Separado%20CineSphere.html).

## 8. Instalación

Requisitos: Windows 10/11, internet la primera vez (se descargan ~2 GB) y unos 3 GB libres.
Dependencias de Python: [servidor/requirements.txt](servidor/requirements.txt).

### Opción rápida: `interfaz\instalar.bat`

Doble clic en **`interfaz\instalar.bat`**. Revisa cada cosa y solo instala lo que falte:

| Paso | Qué revisa | Si falta |
|---|---|---|
| 1 | JDK 25 o más nuevo | lo instala con `winget` (Eclipse Temurin 25) |
| 2 | Python 3.10 o más nuevo | lo instala con `winget` (Python 3.13) |
| 3 | Entorno virtual de la IA en `%LOCALAPPDATA%\CineSphere\venv` | lo crea |
| 4 | Librerías de `servidor/requirements.txt` | `pip install -r requirements.txt` dentro del entorno |
| 5 | Modelos de la IA (CLIP ~600 MB y YuNet) | los descarga |
| 6 | Librerías de la interfaz (JavaFX, Firebase…) | las descarga con Maven |
| 7 | `firebase/config_local.json` | solo avisa: es opcional |

Para **solo revisar** sin instalar nada: `.\interfaz\instalar.bat /revisar`. Si `winget` instala Java o Python por
primera vez, cierra la ventana y vuelve a correr `instalar.bat` para que tome las rutas nuevas.

### Opción manual

1. Instala el **JDK 25** ([adoptium.net](https://adoptium.net)) y **Python 3.10+** ([python.org](https://www.python.org/downloads/)).
2. Crea el entorno de la IA (queda fuera del repositorio, ~1 GB con torch y OpenCV):

```powershell
py -3 -m venv $env:LOCALAPPDATA\CineSphere\venv
```

3. Instala las dependencias de Python, desde `servidor/`:

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe -m pip install -r requirements.txt
```

4. Las librerías de la interfaz las baja Maven la primera vez que se ejecuta.

La interfaz encuentra el entorno sola. Para usar otra carpeta, define la variable `CINESPHERE_VENV`.
Revisión manual: `& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe servidor\verificar_dependencias.py --modelos`.

## 9. Ejecución

**Interfaz**: doble clic en **`interfaz\iniciar.bat`**, o desde `interfaz/`:

```powershell
.\mvnw javafx:run
```

**IA de la cámara**: la interfaz la abre sola con *Probar cámara* o con un bloque *IA automática*. A mano, desde `servidor/`:

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe ia\deteccion_efectos.py
```

La fuente de video se elige sola (`servidor/ia/fuente_video.py`), en este orden:

1. **ESP32-CAM por USB**, si se detecta su adaptador CH340.
2. **Webcam USB de la PC**, si no llega video de la CAM por USB (se prefiere una externa sobre la integrada; sus
   cuadros se reducen a 240 × 176 para que la IA trabaje igual que con la CAM).
3. **ESP32-CAM por WiFi** (`http://IP/stream`).

Si mientras usa la webcam se conecta la ESP32-CAM por USB, cambia sola a la CAM. Con `ia\deteccion_efectos.py COM8`
se usa solo la CAM por USB; con `--ip 192.168.1.72` se indica la IP de la CAM. En `fuente_video.py`,
`WEBCAM_ACTIVA = False` desactiva la webcam y `WEBCAM_INDICE = <n>` fuerza una webcam en particular.

**Firmware del ESP32** (MicroPython 1.28, COM5 en nuestra PC), desde `firmware/`:

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe -m mpremote connect COM5 cp -r config.py main.py commands.py sequencer.py hal net cam : + reset
```

**Firmware de la ESP32-CAM** (COM8), desde `firmware/esp32cam/`:

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe -m mpremote connect COM8 cp config.py main.py : + reset
```

## 10. Presets y Firebase

- **Guardar** (cabecera de la interfaz) abre la ventana *Presets*: guarda la línea de tiempo **asociada al video abierto**
  (se carga sola cada vez que abras ese video) o **suelta** (se elige de la lista).
- La **IA automática** guarda el historial de lo que detectó y qué activó; los botones Enviar, Probar, Detener, etc.
  quedan como eventos con el estado de cada actuador.
- Todo se guarda en la PC (`%USERPROFILE%\.cinesphere\`) y, si Firebase está configurado, también en la nube.
  `firebase/config_local.json` y la llave de servicio **no se suben** al repositorio (`.gitignore`).

## 11. Inteligencia Artificial

La IA corre en la PC (`servidor/ia/`) con **CLIP** (`openai/clip-vit-base-patch32`, librería `transformers`).
`fuente_video.py` elige la cámara, `clasificador.py` compara cada cuadro contra varias frases por clase (la
probabilidad de una clase es la suma de las de sus frases) y `deteccion_efectos.py` publica el video y el resultado
en `http://localhost:8080` para la interfaz y sube cada cambio de escena a Firebase (`mqtt_bridge.py`).

| Clase | Ejemplos de frases | Efecto |
|---|---|---|
| Cítrico | a photo of a lemon, a photo of an orange fruit, a photo of a lime | Humidificador 1, máximo 5 s |
| Mar | a photo of the sea, ocean waves, a boat on the sea | Humidificador 2, máximo 5 s |
| Humo / viento | a photo of smoke, thick fog, wind blowing the trees, a tornado | Humidificadores 3 y 4, ventiladores al 100 % y motor, 5 s que se renuevan |
| Otro (nada) | a photo of a room, a photo of a person, a white wall | Ninguno |

Las decisiones las toma la interfaz (`AiRules.java`) mientras el cursor del video está dentro de un bloque
*IA automática*: cada medio segundo lee las probabilidades y una escena cuenta como detectada si pasa de **0.45 en dos
lecturas seguidas**. Los olores (cítrico y mar) duran como máximo 5 s y entre uno y otro deben pasar al menos 90 s,
para que no se mezclen. PyTorch se limita a 2 hilos (unos 70 ms por cuadro).

## 12. Retos técnicos encontrados

| Problema | Solución |
|---|---|
| La primera placa era un ESP32-S2, que no tiene Bluetooth | Cambiar al ESP32 clásico y reasignar todos los pines en `config.py` |
| La OV3660 fallaba al sacar JPEG por hardware | Capturar en RGB565 y comprimir a JPEG por software |
| El WiFi de la ESP32-CAM se caía con la cámara encendida y el video se congelaba | Mandar el video también por USB, usar solo WiFi 802.11 b/g y encender la cámara solo para ráfagas de 10 fotos |
| La ESP32-CAM tuvo fallos de último momento | Usar una webcam USB (Logitech) conectada a la PC; `fuente_video.py` cambia de fuente sola |
| El motor paso a paso se saltaba pasos al arrancar | Rampa de aceleración de 150 pasos y paso completo con dos bobinas |
| Los humidificadores ACEBOTT no se prendían con nivel alto | Manejarlos como su botón (activos en bajo) y la orden `diffuser_sync` |
| PyTorch ocupaba toda la CPU y el video bajaba a 1.4 cuadros/s | Limitarlo a 2 hilos (2.7 cuadros/s) |
| Los olores se mezclaban si se activaban seguidos | Regla de 5 s máximo por olor y 90 s entre olores |
| Al perder el Bluetooth los actuadores se quedaban encendidos | El ESP32 apaga todo al desconectarse |
| Al apagar el ESP32 se perdía la posición del motor | Guardarla en `posicion.json` y recuperarla al encender |
| El servo no llegaba a los 180° reales con pulsos de 500 a 2500 µs | Subir el pulso máximo a 2700 µs |
| OpenCV 5 ya no trae el lector Caffe del detector de rostros | Cambiar a YuNet (`cv2.FaceDetectorYN`) |
| Los cables de los humidificadores quedaban cortos al girar el servo | Se alargaron 16 cm |

## 13. Documentación

- Reporte final con conclusiones individuales: [docs/reporte_final.pdf](docs/reporte_final.pdf)
- Tabla HAL: [docs/Tabla_HAL_cineSphere4D.docx](docs/Tabla_HAL_cineSphere4D.docx)
- Guía de Firebase: [docs/firebase_guia.md](docs/firebase_guia.md)
- Video de demostración: https://youtu.be/OZ1dtufWd1c
