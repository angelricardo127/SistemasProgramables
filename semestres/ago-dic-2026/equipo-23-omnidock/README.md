# 🔐 OmniDock

### Alcancía inteligente con clasificador de monedas, validador de billetes por visión artificial y seguridad biométrica

![Estado](https://img.shields.io/badge/estado-completado-brightgreen)
![Semestre](https://img.shields.io/badge/semestre-ago--dic--2026-blue)
![Materia](https://img.shields.io/badge/materia-Sistemas%20Programables-orange)
![Plataforma](https://img.shields.io/badge/plataforma-ESP32%20%7C%20MicroPython-green)
![Version](https://img.shields.io/badge/versi%C3%B3n-entrega%20final-green)

> **Semestre:** ago-dic-2026  
> **Materia:** Sistemas Programables — ISC TecNM León  
> **Equipo:** equipo-23-omnidock  

| Nombre | Matrícula | Rol | GitHub |
|--------|-----------|-----|--------|
| Israel Domínguez Zendejas | 23240380 | 🔧 Firmware ESP32 y MQTT | [@IsraelDZ3](https://github.com/IsraelDZ3) |
| Jesús Fernández Olmos | 23240357 | 🧠 Backend Python e IA | [@Jesus-MV056](https://github.com/Jesus-MV056) |
| Emilio Uriel Rocha Manzano | 23240356 | 🔩 Diseño de hardware e Interfaz | [@23240356-Uriel](https://github.com/23240356-Uriel) |

---

## 📑 Contenido

1. [Descripción general](#-descripción-general)
2. [Funcionamiento](#-funcionamiento)
3. [Estructura del repositorio](#-estructura-del-repositorio)
4. [Arquitectura del sistema](#️-arquitectura-del-sistema)
5. [Hardware y Carcasa](#️-hardware-y-carcasa)
6. [Software y firmware](#-software-y-firmware)
7. [Inteligencia artificial](#-inteligencia-artificial)
8. [Interfaz web](#-interfaz-web)
9. [Demostración](#-demostración)
10. [HAL](#-hal--hardware-abstraction-layer)
11. [Esquema Firebase](#-esquema-firebase)
12. [Retos técnicos](#️-retos-técnicos-encontrados)

---

## 📌 Descripción General

**OmniDock** es una alcancía inteligente pensada para **personas con discapacidad visual, adultos mayores y pequeños comerciantes**, quienes tienen dificultad para identificar billetes y monedas por sí mismos y se exponen a fraudes o al llamado "robo hormiga". El sistema recibe el dinero, **valida los billetes con una cámara y un algoritmo de visión artificial, clasifica mecánicamente las monedas, anuncia cada ingreso en voz alta** y resguarda todo tras una puerta que **solo se abre con la huella del dueño**.

A diferencia de una alcancía común o de un lector de billetes aislado, OmniDock integra en un solo dispositivo **validación, conteo, audio y custodia biométrica**, y permite a un familiar de apoyo **consultar el saldo (gráfica por hora, día, semana o mes) y bloquear el sistema de forma remota** desde un Dashboard IoT, todo con componentes accesibles y de bajo costo.

---

## ⚙️ Funcionamiento

```text
 ① Inserta        ② Procesa         ③ Clasifica        ④ Valida        ⑤ Asegura        ⑥ Retiro
   dinero   ──▶     el ingreso  ──▶   e identifica ──▶   por voz   ──▶  e incrementa ──▶  seguro
```

| Paso | Etapa | Qué sucede |
|:----:|-------|-----------|
| 1 | **Inserta dinero** | El usuario coloca un billete o una moneda en su ranura correspondiente. |
| 2 | **Procesa el ingreso** | Una barrera infrarroja de 5 mm detecta el billete en la ranura y activa el motorreductor que lo arrastra (las monedas ruedan por un riel con una ventana para cada moneda y 4 barreras IR entre ellas). |
| 3 | **Clasifica e identifica** | La **ESP32-CAM S3** fotografía el billete y el servidor de IA lo analiza; cada moneda cae por la ventana de su tamaño y se reconoce por la última barrera IR que cruzó antes de caer (**$1, $2, $5 y $10**). |
| 4 | **Valida por voz** | El **DFPlayer Mini** anuncia el resultado: _"Billete de cincuenta pesos aceptado"_ / _"Moneda de diez pesos"_. Si el billete es rechazado, el motor gira en reversa, lo devuelve y el sistema avisa _"Billete no reconocido"_. |
| 5 | **Asegura e incrementa** | Se suma al saldo total y los datos se sincronizan en tiempo real con Firebase RTDB. |
| 6 | **Retiro seguro** | El dueño coloca su huella en el **AS608**; si es válida, el servomotor libera el seguro. El **reed switch MC-38** vigila en todo momento si la puerta se fuerza sin autorización y envía alertas al Dashboard web. |

---

## 🗂️ Estructura del Repositorio

Cumpliendo estrictamente con la rúbrica del proyecto final:

```text
equipo-23-omnidock/
├── firmware/
│   ├── main.py            ← Programa de la ESP32 principal (se sube como main.py)
│   ├── config.example.py  ← Plantilla de credenciales Wi-Fi/MQTT (copiar a config.py)
│   ├── hal/               ← Abstracción de hardware (dispositivos.py)
│   ├── cam/               ← Programa de la ESP32-S3 CAM (cam_s3.py, se sube como main.py)
│   ├── pruebas/           ← Pruebas por componente para Thonny (prueba1 a prueba9)
│   └── audios/            ← generar_audios.py y los MP3 de la microSD
├── servidor/
│   ├── iniciar.ps1        ← Enciende la zona móvil, busca la cámara y arranca todo
│   ├── zona_movil.ps1     ← Enciende la zona móvil de Windows
│   ├── mqtt_bridge.py     ← Puente Mosquitto-Firebase, IA de billetes y saldo
│   ├── requirements.txt   ← Dependencias pip
│   ├── ia/                ← Red de billetes (red_billetes.py, clasificador.py, calibrar.py, modelo/)
│   └── mosquitto/         ← Configuración del broker
├── firebase/
│   ├── reglas.json        ← Reglas de seguridad RTDB
│   └── esquema.md         ← Documentación de colecciones
├── hardware/
│   ├── README.md          ← Descripción de conexiones
│   ├── InstruccionesArmado.md
│   ├── esquematico.png    ← Diagrama de circuito
│   └── stl/               ← Las 8 piezas de la carcasa para imprimir y su guía
├── interfaz/
│   ├── index.html         ← Dashboard IoT con Chart.js
│   └── README.md          ← Documentación frontend
├── media/                 ← Diagrama 2D, armado 3D, vistas de la carcasa y fotos del prototipo
│   ├── dashboard/         ← Capturas del dashboard funcionando
│   └── firebase/          ← Capturas de los datos guardados en Firebase
├── docs/
│   └── HAL.md             ← Mapeo de pines hardware
├── ARRANQUE.md            ← Cómo encender todo, paso a paso
├── INICIAR_OMNIDOCK.bat   ← Doble clic: zona móvil, servidor y dashboard
└── README.md              ← Este documento
```

---

## 🏗️ Arquitectura del Sistema

El sistema utiliza un **Broker Mosquitto Local** (PC del equipo) para máxima velocidad y privacidad en la transmisión de imágenes y telemetría, prescindiendo de brokers públicos.

| Capa | Responsabilidad |
|------|-----------------|
| **1. Percepción (Edge)** | Clasificación de monedas por ventanas con 4 barreras IR entre ellas y detección/captura de billetes (5.ª barrera IR de 5 mm + ESP32-CAM S3). Autenticación biométrica (AS608) y monitoreo magnético (MC-38). Publicación MQTT vía MicroPython. |
| **2. Control (Servidor)**| Recepción MQTT, procesamiento de imagen con `OpenCV` + `BankNote-Net (ONNX)` + red neuronal en `NumPy` para clasificación de billetes. Generación de comandos hacia actuadores. |
| **3. Telemetría (Nube)** | El servidor escribe el historial en `Firebase RTDB`. El dashboard web lee vía WebSockets para mostrar gráficas y alertas en tiempo real. |

### Tópicos MQTT (Broker Mosquitto Local)

| Tópico | Dirección | Descripción | Estado |
|--------|-----------|-------------|--------|
| `omnidock/sensor/moneda` | ESP32 → Broker | Moneda detectada en la rampa ($1, $2, $5, $10) | ✅ Implementado |
| `omnidock/sensor/billete_in`| ESP32 → Broker | Presencia de billete en ranura de entrada | ✅ Implementado |
| `omnidock/sensor/huella` | ESP32 → Broker | Usuario identificado (ID) por el lector AS608 | ✅ Implementado |
| `omnidock/sensor/puerta` | ESP32 → Broker | Estado físico de la puerta (Reed Switch MC-38) | ✅ Implementado |
| `omnidock/cam/frame` | CAM → Broker | Fotograma de respaldo (la foto se pide por HTTP `/capture`) | ✅ Implementado |
| `omnidock/actuador/puerta/cmd`| Broker → ESP32 | Abrir/cerrar seguro del servomotor MG90S | ✅ Implementado |
| `omnidock/actuador/motor/cmd` | Broker → ESP32 | Avanzar, expulsar o detener el motor de billetes | ✅ Implementado |
| `omnidock/actuador/audio/cmd` | Broker → ESP32 | Pista MP3 a reproducir en el DFPlayer Mini | ✅ Implementado |
| `omnidock/actuador/huella/cmd` | Broker → ESP32 | Registrar una huella nueva en el AS608 | ✅ Implementado |
| `omnidock/actuador/luz/cmd` | Broker → ESP32 | Prender o apagar los LED blancos de la cámara | ✅ Implementado |
| `omnidock/servidor/saldo` | Servidor → Interfaz| Resumen JSON de saldo, desglose e historial | ✅ Implementado |
| `omnidock/servidor/historico` | Servidor → Interfaz | Serie `[[ms, saldo], ...]` con cada cambio de saldo, para la gráfica (retenido) | ✅ Implementado |
| `omnidock/servidor/retiro` | Interfaz → Servidor | Cantidad que se sacó de la bóveda (`{"monto": 530}`); la bocina dice el monto | ✅ Implementado |
| `omnidock/servidor/ingreso_manual` | Interfaz → Servidor | Moneda o billete que entró y no se detectó (`{"billetes": {"200": 1}}`) | ✅ Implementado |

---

## 🛠️ Hardware y Carcasa

*Carcasa cerrada impresa en 3D (PLA negro, 4 módulos apilables) que oculta las protoboards y el cableado. Las piezas están en [`hardware/stl/`](hardware/stl/).*

| Frente | Atrás | Corte | Explosionada |
|---|---|---|---|
| ![frente](media/carcasa_frente.png) | ![atrás](media/carcasa_atras.png) | ![corte](media/carcasa_corte.png) | ![explosionada](media/carcasa_explosionada.png) |

| # | Componente | Tipo | Cantidad | Costo MXN |
|---|-----------|------|----------|-----------|
| 1 | ESP32 DevKit V1 | Microcontrolador | 1 | $130 |
| 2 | Freenove ESP32-S3 WROOM CAM (GC0308) | Cámara | 1 | $330 |
| 3 | Barrera IR 5 mm (par LED IR 940 nm + fototransistor; 100 Ω / 100 kΩ, en la ranura 100 Ω / 10 kΩ) | Sensor | 5 pares | $75 |
| 4 | Lector de huella óptico AS608 | Sensor estrella | 1 | $290 |
| 5 | Sensor magnético Reed Switch MC-38 | Sensor | 1 | $50 |
| 6 | Servomotor MG90S | Actuador | 1 | $68 |
| 7 | Motorreductor DC 1:48 + llanta | Actuador | 1 | $70 |
| 8 | Módulo puente H L298N | Driver PWM | 1 | $82 |
| 9 | Reproductor MP3 DFPlayer Mini | Actuador audio | 1 | $63 |
| 10 | Altavoz pequeño 8 Ω, 3 W | Actuador audio | 1 | $45 |
| 11 | Tarjeta microSD 8 GB | Almacenamiento | 1 | $85 |
| 12 | Cargador 5 V / 3 A con clema (alimenta toda la alcancía) | Energía | 1 | $140 |
| 13 | Protoboard de 830 puntos | Conectividad | 2 | $150 |
| 14 | Cables Dupont surtidos | Conectividad | 1 paquete | $55 |
| 15 | Rollo de filamento PLA negro 1 kg (carcasa impresa en 3D) | Carcasa | 1 rollo | $280 |
| 16 | Tornillería M3 (30 M3×10 + 1 M3×50) | Carcasa | 1 juego | $45 |
| **Total** | | | | **$1,958 MXN** |

Además: resistencias (100 Ω, 220 Ω, 1 kΩ, 10 kΩ y 100 kΩ), capacitores (1000 µF, 100 µF y 100 nF) y 3 LED blancos.

### Cumplimiento de requisitos de la materia

| Requisito | Cumplimiento |
|-----------|--------------|
| Mínimo 3 sensores | ✅ Barreras infrarrojas de 5 mm LED IR + fototransistor (×5: 4 en riel de monedas y 1 en ranura de billetes), lector de huella AS608, reed switch MC-38 |
| Mínimo 3 actuadores reales | ✅ Servomotor MG90S, motorreductor DC con puente H L298N, DFPlayer Mini + altavoz |
| Cámara | ✅ ESP32-S3 CAM |
| Componente estrella (no convencional)| ✅ Lector de huella dactilar óptico AS608 |

### Diagrama de conexiones

El esquemático completo se encuentra exportado dentro de la carpeta `hardware/`.

![Diagrama de conexiones](hardware/esquematico.png)

![Armado dentro de la carcasa](media/armado_3D_carcasa.png)

---

## 💻 Software y Firmware

**1. Requisitos del servidor Python (Python 3.10 o más nuevo):**
```bash
pip install -r servidor/requirements.txt
```

**Broker Mosquitto local (puertos 1883 y 8884 WebSockets):** crea el usuario una vez y arráncalo desde `servidor/mosquitto/` (detalles en [`servidor/mosquitto/LEEME.md`](servidor/mosquitto/LEEME.md)):
```bash
cd servidor/mosquitto
mosquitto_passwd -c passwd omnidock
mosquitto -c omnidock.conf -v
```

**2. Cargar el firmware en la ESP32 y ESP32-CAM S3:**
Crear el archivo `firmware/config.py` copiando `config.example.py` (está ignorado por Git: ahí van los nombres y contraseñas de las redes). La primera red es la **zona móvil de Windows** de la laptop (2.4 GHz), con broker `192.168.137.1`; así funciona igual en casa y en la escuela. Cargar `main.py`, `config.py` y la carpeta `hal/` con `dispositivos.py` en la ESP32 principal; y `cam_s3.py` (como main.py) junto a `config.py` en la ESP32-CAM S3. Para revisar cada componente por separado están `firmware/pruebas/prueba1_sensores.py` a `prueba9_barreras_monedas.py` (se corren en Thonny).

**3. Ejecutar el servidor puente (IA + Firebase):** pon `credenciales_firebase.json` (cuenta de servicio de Firebase) dentro de `servidor/` y, en PowerShell:
```powershell
cd servidor
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
```
O doble clic en `INICIAR_OMNIDOCK.bat` (hace lo mismo). `iniciar.ps1` cierra cualquier servidor anterior, revisa Mosquitto, enciende la zona móvil, encuentra la IP de la cámara, abre el dashboard y arranca `mqtt_bridge.py` (`-SinFirebase` para probar sin internet). Guía completa de encendido: [`ARRANQUE.md`](ARRANQUE.md).
La IA usa el modelo `servidor/ia/modelo_billetes.npz`, que se entrena con fotos de la propia cámara (`python ia/calibrar.py capturar …`, `entrenar` y `probar`; pasos en [`servidor/ia/LEEME.md`](servidor/ia/LEEME.md)).

**4. Abrir la interfaz web:**
Abrir el archivo `interfaz/index.html` en el navegador de la laptop (lo abre `iniciar.ps1`); se conecta solo a `ws://127.0.0.1:8884` por WebSockets.

---

## 🧠 Inteligencia Artificial

- **Modelo:** transferencia de aprendizaje. La red **BankNote-Net** (ONNX, ya entrenada con billetes de varios países, incluidos pesos mexicanos) saca las características de la foto con `cv2.dnn`, y una red neuronal pequeña en **NumPy**, entrenada con fotos de la propia cámara, decide la denominación. Código en `servidor/ia/` (`red_billetes.py`, `clasificador.py`, `calibrar.py`).
- **Qué detecta:** billetes mexicanos de **$20, $50, $100, $200 y $500**, más una clase "nada" (ranura vacía, papel u objetos) para rechazar lo desconocido.
- **Cómo toma decisiones:**
  - Junta **hasta 3 fotos útiles** mientras el billete avanza (`STEP`, hasta 6 avances), con los LED blancos prendidos; descarta las fotos donde el billete todavía no llega.
  - **Billete válido:** si la probabilidad es ≥ 0.65 y le gana por ≥ 0.15 a la segunda opción (con ≥ 0.93 basta una foto; si no, toma hasta 3), publica `PULL`, suma al saldo, anuncia la denominación por voz y guarda el evento en Firebase.
  - **Billete rechazado:** si no alcanza la confianza o parece algo desconocido, publica `REJECT`, el motor lo devuelve y suena el aviso.
- **Entrenamiento:** `python ia/calibrar.py capturar …`, `entrenar` y `probar` (pasos en `servidor/ia/LEEME.md`). Con 580 fotos reales de 60 billetes más 300 sintéticas, la variante elegida reconoce **196 de 202** billetes que nunca vio y **no se equivoca en ninguno**.

---

## 🖥️ Interfaz Web

Dashboard de **alto contraste y lectura sencilla** ubicado en `interfaz/index.html`, diseñado para el monitoreo completo del sistema.

| Elemento | Descripción |
|----------|-------------|
| 💰 Saldo total | Monto acumulado actualizado en tiempo real vía WebSockets |
| 📈 Gráfica Histórica | Chart.js con el saldo al final de cada periodo (línea) y lo que entró (barras). Por defecto muestra los últimos 30 **días**; con los botones **Hora / Día / Semana / Mes** cambia a 24 horas, 12 semanas o 12 meses. El historial se guarda en `servidor/historico_saldo.json` y en Firebase, así que no se pierde al reiniciar |
| 💵 Desglose | Conteo individual de monedas y billetes ingresados |
| 🚪 Estado de la puerta | Indicador visual (Segura / Alerta apertura) en sincronía con el MC-38 |
| 🔴 Control remoto | Botones para liberar o bloquear el seguro biométrico a distancia y registrar nuevas huellas dactilares |
| 🔓 Bóveda abierta | Al entrar una huella válida aparece **"¡Bóveda abierta!"** en rojo, y la bocina pide anotar en la página lo que se retire |
| 💸 Retirar dinero | Se escribe la cantidad que se sacó (o "Vaciar Todo"); el servidor la resta del saldo, ajusta el desglose con la combinación de piezas de la bóveda que da esa cantidad con menos piezas, lo guarda en Firebase y la bocina dice el monto ("Retiraste quinientos treinta pesos") |
| ➕ Ingreso no detectado | Si la alcancía se tragó una moneda o billete sin sumarlo, se elige cuál y cuántos, y se suma al saldo |
| 📅 Historial y Alertas | Bitácora en vivo que marca en rojo intenso cualquier evento de seguridad (rechazos biométricos o billetes falsos) |

![Dashboard en vivo: saldo, desglose por denominación y bitácora, sincronizado con Firebase](media/dashboard/dashboard_en_vivo.png)

---

## 🎥 Demostración

**Video de demostración (YouTube):** [▶️ Video Demostrativo OmniDock](https://youtu.be/RBIDb5854AY?si=1kri7ZHZFzg97akt)

### Fotos del prototipo final

| Vista frontal | Evidencia del Circuito |
|--------------|------------------------|
| ![frontal](media/prototipo-frontal.jpg) | ![circuito](media/circuito.jpg) |

---

## 📋 HAL — Hardware Abstraction Layer

Documento completo: [`docs/HAL.md`](docs/HAL.md).

| Componente | Pin ESP32 | E/S | Tópico MQTT | Formato |
|-----------|-----------|-----|-------------|---------|
| Barrera IR 0 Monedas — antes de la ventana de $1 | GPIO 13 | Entrada (3.3 V, 100 kΩ pull-up) | `omnidock/sensor/moneda` | JSON `{"valor": 1\|2\|5\|10}` |
| Barrera IR 1 Monedas — entre $1 y $2 | GPIO 14 | Entrada (3.3 V, 100 kΩ pull-up) | `omnidock/sensor/moneda` | JSON `{"valor": 2\|5\|10}` |
| Barrera IR 2 Monedas — entre $2 y $5 | GPIO 26 | Entrada (3.3 V, 100 kΩ pull-up) | `omnidock/sensor/moneda` | JSON `{"valor": 5\|10}` |
| Barrera IR 3 Monedas — entre $5 y $10 | GPIO 34 | Entrada (3.3 V, 100 kΩ pull-up) | `omnidock/sensor/moneda` | JSON `{"valor": 10}` |
| Barrera IR Ranura Billete (5 mm) | GPIO 32 | ADC (3.3 V, 10 kΩ pull-up) | `omnidock/sensor/billete_in` | JSON `{"detectado": 1}` |
| Reed Switch Puerta (MC-38)| GPIO 15 | Entrada (3.3 V) | `omnidock/sensor/puerta` | JSON `{"abierta": bool}` |
| Lector Huella AS608 | **GPIO 5 / 4** | UART2 (3.3 V) | `omnidock/sensor/huella` | JSON `{"id": int, "acceso": true}` |
| Servomotor Seguro (MG90S) | GPIO 2 | PWM (5.0 V) | `omnidock/actuador/puerta/cmd`| Texto `"OPEN"` / `"CLOSE"` |
| L298N (Motor DC Billetes) | 18, 19, 21 | Digital (motor a 5.0 V) | `omnidock/actuador/motor/cmd` | Texto `"PULL"` / `"REJECT"` |
| DFPlayer Mini (Audio MP3) | GPIO 27 / 25| UART1 (5.0 V) | `omnidock/actuador/audio/cmd` | JSON `{"pista": int}` |
| Cámara ESP32-CAM S3 | Wi-Fi (HTTP `/capture`) | Alimentación 5.0 V | `omnidock/cam/frame` (respaldo) | Imagen 160×120 |
| 3 LED blancos de la cámara | GPIO 23 | Salida (prenden con 0) | `omnidock/actuador/luz/cmd` | Texto `"ON"` / `"OFF"` |

---

## 🔥 Esquema Firebase

El servidor guarda todo en **Firebase Realtime Database** dentro del nodo `/omnidock/`, en cinco colecciones (detalles en [`firebase/esquema.md`](firebase/esquema.md)):

| Colección | Qué guarda |
|---|---|
| `lecturas/{timestamp}` | Cada moneda, huella, apertura de puerta e ingreso manual |
| `eventos_ia/{timestamp}` | Cada billete: lo que detectó la IA, su confianza y si se guardó o se devolvió |
| `retiros/{timestamp}` | Cada retiro registrado en el dashboard y las piezas que se descontaron |
| `historico_saldo/{timestamp}` | El saldo cada vez que cambia (para la gráfica) |
| `estado_actual` | Saldo, desglose de monedas y billetes, puerta y bitácora |

Solo el servidor escribe (SDK de administrador); las reglas cierran la lectura y escritura a cualquier otro cliente.

| | |
|---|---|
| ![Colecciones de OmniDock en Firebase](media/firebase/01_vista_general.png) | ![Estado actual: saldo y desglose](media/firebase/02_estado_actual.png) |
| ![Lecturas de sensores](media/firebase/03_lecturas.png) | ![Eventos de la IA: billete aceptado y rechazados](media/firebase/04_eventos_ia.png) |
| ![Retiros registrados](media/firebase/05_retiros.png) | ![Historial del saldo para la gráfica](media/firebase/06_historico_saldo.png) |

![Reglas de seguridad: lectura y escritura cerradas](media/firebase/07_reglas_seguridad.png)

---

## ⚠️ Retos técnicos encontrados

1. **Caída de voltaje en alimentación:** los picos del motor y del servo reiniciaban la ESP32, y la ESP32-S3 CAM no llegaba a conectarse al Wi-Fi si compartía fuente. Quedaron **dos fuentes**: un **cargador de 5 V / 3 A** para el circuito y la ESP32 (por VIN), y la **MB102** con un eliminador de 9 V solo para la cámara (sin tarjeta SD). El riel de 3.3 V sale del pin 3V3 de la ESP32, hay 100 µF junto a cada placa y actuador, y todos los GND van unidos.
2. **Pines UART en placa de 30 pines:** El diseño teórico utilizaba los GPIO 16 y 17 para el lector biométrico AS608, pero la tarjeta de desarrollo física de 30 pines no los exponía. Se solucionó reasignando el bus UART2 por software a los pines 5 y 4.
3. **Monedas rodando muy rápido:** una moneda corta cada haz solo 0.8–4 ms, y midiendo en milisegundos se perdían. Las barreras se leen por interrupción y se miden en microsegundos (`time.ticks_us()`), aceptando pulsos desde 0.5 ms; la moneda vale según la última barrera que cruzó antes de caer.
4. **Bloqueo Wi-Fi interno (`OSError`):** El ESP32 se bloqueaba frecuentemente al hacer reinicios suaves en Thonny o reconexiones. Se mitigó implementando una rutina en `main.py` que apaga y enciende la interfaz WLAN (`wlan.active(False)`) para limpiar el estado interno antes de conectar al broker.
5. **Sensor de billetes saturado:** con 100 kΩ el receptor de la ranura no notaba el billete (subía apenas 0.15 V). Con 10 kΩ el billete sube 1.1–1.9 V sobre el reposo (1.2 V vacío, 2.4 V con billete) y el umbral (reposo + 0.50 V) se calcula solo al arrancar.
6. **Servo caliente:** dejar el pulso PWM activo forzaba el servo contra el cerrojo (~1 A). Ahora se corta el pulso 450 ms después de moverlo.
