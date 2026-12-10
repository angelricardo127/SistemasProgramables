# SafeDrop IA — Diagrama eléctrico de baja tensión

**Equipo 09 · Sistemas Programables · ISC TecNM León · agosto-diciembre 2026**  
**Firmware:** ESP32 de control y ESP32-S3 de visión.  
**Estado:** pines verificados en el código publicado y montaje funcional sin protoboard confirmado por el equipo el 28/11/2026. La distribución de cargadores, el ramal de 5 V, los valores de resistencias y la conexión del buzzer fueron confirmados; el esquema representa las conexiones nominales del circuito de control.

## 1. Alimentación y señales

![Esquema electrónico de control](esquematico_control.svg)

El esquema identifica terminales mediante nombres de red; etiquetas iguales representan la misma conexión.

```mermaid
flowchart LR
  subgraph P["Fuentes USB independientes (5 V nominales)"]
    F1["Cargador negro<br/>5 V / 2 A"]
    F2["Samsung EP-TA200<br/>5 V / 2 A"]
    F3["Samsung EP-TA800<br/>5 V / 3 A"]
  end
  subgraph C["Control · ESP32"]
    ESP["ESP32<br/>USB · 3V3 · GND"]
    V5["Pin 5 V de ESP32<br/>PIR, HC-SR04 y relé"]
    V3["3V3"]
    G["GND común de control y servo"]
    PIR["PIR HC-SR501"]
    LDR["LDR LM393"]
    US["HC-SR04"]
    DIV["Divisor ECHO<br/>2 kΩ y 3 kΩ"]
    R["Relé canal 1<br/>activo LOW"]
    B["Buzzer"]
    HX["HX711"]
    CEL["Celda de carga 5 kg"]
  end
  subgraph V["Visión independiente"]
    CAM["ESP32-S3"]
    OV["OV3660 · RGB565 320 × 240"]
  end
  subgraph S["Seguro"]
    SER["SG90"]
  end
  F1 ==>|USB 5 V| ESP
  F2 ==>|USB 5 V| CAM
  F3 ==>|5 V nominales, adaptador USB-C a A| SER
  ESP ==>|3V3| V3
  ESP --- G
  ESP ==>|pin 5 V| V5
  V5 --> PIR
  V5 --> US
  V5 --> R
  V3 --> LDR
  V3 --> HX
  PIR -->|OUT · GPIO27| ESP
  LDR -->|AO · GPIO34| ESP
  ESP -->|TRIG · GPIO18| US
  US -->|ECHO| DIV
  DIV -->|GPIO19| ESP
  ESP -->|IN1 · GPIO26| R
  ESP -->|GPIO25| B
  ESP -->|PWM GPIO23| SER
  HX -->|DT · GPIO32| ESP
  ESP -->|SCK · GPIO33| HX
  CEL <-->|E+/E-/A+/A-| HX
  G --- SER
  CAM <--> OV
  R -.-> LUZ["Iluminación<br/>circuito de potencia fuera del esquema"]
  classDef supply fill:#fff1df,stroke:#b97519,color:#292929
  classDef logic fill:#e0f2fe,stroke:#287aaa,color:#13283b
  classDef pending fill:#fff8e1,stroke:#ad7600,stroke-dasharray:5 3,color:#292929
  class F1,F2,F3 supply
  class ESP,CAM logic
  class DIV,LUZ pending
```

Las líneas gruesas representan la alimentación USB o del servo; las flechas de señal muestran la dirección funcional. Cada sensor de control y el divisor ECHO llevan GND al GND común de control; se omiten estas líneas repetidas para mantener legible el esquema. La ESP32-S3 no requiere conexiones GPIO ni GND hacia la ESP32 estándar: se comunica por Wi-Fi. Los positivos de fuentes independientes no se unen. No conectar una fuente de 5 V al riel 3V3 ni a los GPIO.

Distribución confirmada: cargador negro para ESP32 estándar, EP-TA200 para ESP32-S3 y EP-TA800 para SG90. PIR, HC-SR04 y relé toman 5 V del pin de la ESP32 estándar. Verificar capacidad de corriente del pin y salida de 5 V del adaptador del servo; no usar voltajes de carga rápida.

## 2. Tabla de conexiones

| Componente | Alimentación prevista | Terminales de señal | Estado |
|---|---|---|---|
| PIR HC-SR501 | Pin 5 V ESP32 y GND común | OUT → GPIO27 | GPIO y alimentación confirmados |
| LDR LM393 | 3V3 y GND según esquema previo | AO → GPIO34; DO libre | GPIO confirmado; tensión nominal según diseño |
| HC-SR04 | Pin 5 V ESP32 y GND común | GPIO18 → TRIG; ECHO → divisor → GPIO19 | Resistencias de 2 kΩ y 3 kΩ confirmadas; orden nominal representado |
| Relé 5 V, canal 1 | Pin 5 V ESP32 y GND común | GPIO26 → IN1; IN2 libre | LOW activo; circuito de potencia fuera del esquema |
| Buzzer activo | GPIO25 y GND, conexión directa reportada | GPIO25 | Verificar corriente nominal y compatibilidad con GPIO |
| SG90 | 5 V independiente y GND común | Naranja → GPIO23 PWM, rojo → +5 V, marrón → GND | PWM 50 Hz; 1400 µs cerrado, 1600 µs abierto; 700 ms y PWM a cero |
| HX711 | 3V3 si módulo compatible, GND | DT → GPIO32; GPIO33 → SCK | GPIO confirmado; alimentación nominal según diseño |
| Celda de carga 5 kg | Excitación desde HX711 | E+, E-, A+, A- | Asignación de colores según kit: rojo E+, negro E-, blanco A-, verde A+; verificar etiquetas |
| ESP32-S3 + OV3660 | USB 5 V independiente | Conexión interna de cámara | V3.7 usa Camera() con RGB565 y QVGA; GPIO internos definidos por firmware de cámara, no por este script |

### Divisor de tensión del HC-SR04

```text
ECHO (5 V) ---- R1 ----+---- GPIO19
                       |
                       R2
                       |
                      GND
```

El equipo confirmó resistencias de 2 kΩ y 3 kΩ. La disposición prevista es R1 = 2 kΩ entre ECHO y GPIO19, y R2 = 3 kΩ entre GPIO19 y GND. El nodo teórico a 5 V es 3.0 V. El orden dibujado es el nominal del diseño; no se registró una medición independiente. No conectar ECHO directamente. Los valores alternativos de la guía histórica no representan los instalados.

## 3. Arquitectura de comunicación histórica V3 (no es cableado)

Consultar [arquitectura actual](../docs/resultados.md).

```mermaid
flowchart LR
  CTRL["ESP32 V3.6<br/>sensores y actuadores"] <-->|Wi-Fi / MQTT| M["Mosquitto PC · 1883"]
  CAM["ESP32-S3 V3.7<br/>OV3660"] <-->|Wi-Fi / MQTT| M
  CAM -->|HTTP · BMP| IA["Python · servidor QR + IA"]
  M <-->|eventos y órdenes| IA
  IA <-->|validar y consumir| QR[("SQLite · pases QR")]
  M --> MON["Monitor Firebase V3"]
  MON --> FS[("Cloud Firestore")]
  FS -->|lectura| D["Dashboard V2 · localhost:8080"]
  D -->|crear pase| QR
  IA --> JPG["Evidencias IA locales"]
  JPG --> D
```

El PIR inicia una captura IA independiente; YOLO11n detecta personas sin autorizar la apertura. El pase QR se consume en SQLite antes de publicar ABRIR. La ESP32 de control exige una referencia de peso reciente y estable; tras confirmar un depósito, el SG90 recibe la orden de bloqueo 10 s después del aviso. No existe confirmación electrónica de posición de la puerta. Las IP de la última prueba fueron PC 192.168.1.25, cámara 192.168.1.26 y control 192.168.1.27; pueden variar por DHCP.

## 4. Alcance del esquema

Confirmado: montaje sin protoboard, distribución de tres cargadores independientes, alimentación de PIR/HC-SR04/relé desde el pin 5 V de la ESP32, resistencias de 2 kΩ y 3 kΩ y buzzer directo a GPIO25/GND.

Las mediciones independientes del orden físico del divisor, tensión de LDR/HX711, consumo del buzzer y del ramal de 5 V y tensión del adaptador del servo bajo carga no forman parte del registro de pruebas. El esquema se limita al circuito de control de baja tensión; no incluye conexiones de potencia de iluminación.

## Fuentes internas

- [Firmware ESP32 definitivo](../firmware/main.py)
- [Firmware ESP32-S3](../firmware/cam/main.py)
- [Tabla HAL](tabla_hal.md) y [guía de construcción histórica](montaje_protoboard.md)
- [Evidencias de construcción y montaje](../media/evidencias_montaje/README.md)
- [Servidor y dashboard](../servidor/README.md)
