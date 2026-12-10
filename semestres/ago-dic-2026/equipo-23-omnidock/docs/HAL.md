# 📋 Hardware Abstraction Layer (HAL)

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `HAL.md`  
> **Objetivo:** Asignación de pines, niveles lógicos, energía y tópicos MQTT de la ESP32 principal.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026


Esta tabla documenta la asignación definitiva de pines del microcontrolador (ESP32 DevKit V1), niveles lógicos, distribución de energía y los tópicos MQTT correspondientes para la capa de abstracción de hardware, cumpliendo con la rúbrica de integración del Sprint 1 al 4.

## Mapa de Pines y Tópicos MQTT (Nodo Principal ESP32)

| # | Componente | Tipo | Pin ESP32 | Nivel Lógico | Tópico Publicación (TX) | Tópico Suscripción (RX) | Unidad / Formato |
|---|------------|------|-----------|--------------|-------------------------|-------------------------|------------------|
| 1 | Barrera IR 0 Monedas — antes de la ventana de $1 | Sensor (LED IR + fototransistor 5 mm) | GPIO 13 | Entrada 3.3V (`0` libre, `1` cortado) | `omnidock/sensor/moneda` | — | JSON `{"valor": 1\|2\|5\|10}` |
| 2 | Barrera IR 1 Monedas — entre $1 y $2 | Sensor (LED IR + fototransistor 5 mm) | GPIO 14 | Entrada 3.3V (`0` libre, `1` cortado) | `omnidock/sensor/moneda` | — | JSON `{"valor": 2\|5\|10}` |
| 3 | Barrera IR 2 Monedas — entre $2 y $5 | Sensor (LED IR + fototransistor 5 mm) | GPIO 26 | Entrada 3.3V (`0` libre, `1` cortado) | `omnidock/sensor/moneda` | — | JSON `{"valor": 5\|10}` |
| 4 | Barrera IR 3 Monedas — entre $5 y $10 | Sensor (LED IR + fototransistor 5 mm) | GPIO 34 | Entrada 3.3V (`0` libre, `1` cortado) | `omnidock/sensor/moneda` | — | JSON `{"valor": 10}`|
| 5 | Barrera IR Ranura Billete | Sensor (LED IR + fototransistor 5 mm) | GPIO 32 | ADC1 3.3V (umbral automático ≈ 1.6 V) | `omnidock/sensor/billete_in` | — | JSON `{"detectado": 1}` |
| 6 | Lector Huella AS608 | Sensor | GPIO 5 / 4 | UART2 3.3V | `omnidock/sensor/huella` | `omnidock/actuador/huella/cmd` | JSON `{"id": int}` |
| 7 | Reed Switch (MC-38) | Sensor | GPIO 15 | Entrada 3.3V | `omnidock/sensor/puerta` | — | JSON `{"abierta": bool}` |
| 8 | Servomotor MG90S | Actuador| GPIO 2 | PWM 50 Hz (alimentado a 5 V) | — | `omnidock/actuador/puerta/cmd` | String `OPEN`/`CLOSE` |
| 9 | L298N (Motor DC) | Actuador| 18, 19, 21 | Digital 3.3V | — | `omnidock/actuador/motor/cmd` | String `PULL`/`REJECT`/`STEP`/`HOLD` |
| 10| DFPlayer Mini | Actuador| GPIO 27 / 25| UART1 5.0V | — | `omnidock/actuador/audio/cmd` | JSON `{"pista": int}` |
| 11| Cámara ESP32-CAM S3 | Cámara | Wi-Fi | HTTP `/capture` y `/stream` | `omnidock/cam/frame` (respaldo) | — | Imagen 160×120 |
| 12| 3 LED blancos de la cámara | Actuador | GPIO 23 | Digital 3.3V (prenden con `0`) | — | `omnidock/actuador/luz/cmd` | String `ON`/`OFF` |

## Distribución de Energía y Circuito Físico

* **Alimentación de 5V (Potencia):** Alimenta el pin VIN/5V del ESP32 DevKit V1 principal, pin 5V de la ESP32-CAM S3, pin VCC del módulo DFPlayer Mini (con 100 µF entre VCC y GND), el cable rojo del Servomotor MG90S (con 100 µF junto a su conector), los 3 LED blancos (220 Ω cada uno) y los bornes **12V y 5V del L298N** (con el jumper 5V-EN quitado). El cargador de 5 V / 3 A entra por una clema con un capacitor de 1000 µF.
* **Riel de 3.3V (desde el pin 3V3 de la ESP32):** Alimenta las **5 barreras infrarrojas de 5 mm** (las **4 de monedas** usan **100 Ω** en el LED IR negro y **100 kΩ** en el fototransistor transparente, dando `~0.02 V` libre y `~2.81 V` con moneda; la **5.ª de billetes en GPIO 32** usa **100 Ω** en el LED IR negro y **10 kΩ** en el fototransistor transparente, dando `~0.7–0.9 V` libre y `~2.6 V` con billete; el umbral se calcula solo al arrancar con `MARGEN_IR_BILLETE_V = 0.90`) y el pin `V` del lector de huellas biométrico AS608. Esta configuración protege las entradas GPIO del microcontrolador, que operan estrictamente a 3.3V.
* **Tierra Común (Línea Azul GND Protoboard):** Unifica absolutamente todos los pines GND (fuente de poder, ambas placas ESP32, driver L298N, las 5 barreras IR, AS608, MC-38, DFPlayer y servomotor) para evitar ruido eléctrico, inestabilidad y errores de comunicación UART.