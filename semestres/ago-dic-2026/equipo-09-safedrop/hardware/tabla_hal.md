# SafeDrop — Tabla HAL (equipo 09)

**Integrantes:** Alan Medina Rivas (23240426) · Victor Hugo Ojeda Cabrera (23240390)

**Semestre:** ago-dic-2026 · **Estado:** pines del montaje integrado
definidos. El equipo reportó 6/6 pruebas IA, 11/11 de entrega con IA y 7/7 de bloqueo automático aprobadas; umbral 17 cm comprobado.

## Hardware integrado

| # | Componente | Tipo | Pin ESP32 de control | Tópico publicación | Tópico suscripción | Estado |
|---|---|---|---|---|---|---|
| 1 | PIR HC-SR501 | Sensor | GPIO27 (OUT) | `safedrop/sensores/pir` | — | Probado individualmente por MQTT |
| 2 | LDR LM393 (AO) | Sensor | GPIO34 (ADC1) | `safedrop/sensores/ldr` | — | Probado individualmente por MQTT |
| 3 | HC-SR04 | Sensor | GPIO18 TRIG / GPIO19 ECHO con divisor | `safedrop/sensores/distancia` | — | Probado individualmente por MQTT |
| 4 | Relé 5 V 2 canales (canal 1) | Actuador iluminación | GPIO26 IN1 | `safedrop/estado/rele` | `safedrop/rele/cmd` | MQTT y modo AUTO reportados; alimentación desde pin 5 V |
| 5 | Servo SG90 | Actuador cerradura | GPIO23 PWM | `safedrop/estado/puerta` | `safedrop/v5/seguro/cmd` | Orden autenticada HMAC; apertura y cierre probados |
| 6 | Buzzer activo 3.3 V | Actuador aviso | GPIO25 | `safedrop/eventos/objeto` (evento del sistema) | `safedrop/buzzer/cmd` | Directo GPIO25/GND, consumo no caracterizado |
| 7 | Iluminación | Carga del relé | Sin GPIO directo; se conmuta por relé | — | — | Circuito de potencia fuera del esquema de control |
| 8 | ESP32-S3 + OV3660 | Visión, MCU separado | No comparte GPIO con ESP32 de control | `safedrop/camara/foto`, `safedrop/camara/ia` | `safedrop/camara/cmd` | MQTT/HTTP, QR e IA integrados |
| 9 | Celda de carga 5 kg + HX711 | **Sensor no convencional** | GPIO32 DT / GPIO33 SCK | `safedrop/sensores/peso_raw`, `safedrop/sensores/peso_g` | `safedrop/peso/cmd` | Integrado; depósito comprobado y calibración provisional |

**Sensor no convencional confirmado:** celda de carga de 5 kg con modulo HX711. DOUT GPIO32 y SCK GPIO33; se reporto tara y calibracion preliminar por MQTT.

## Distribución de alimentación y señales

- **3V3 ESP32:** LDR LM393 y módulo HX711 de cuatro pines si su VCC admite 3.3 V. Buzzer de 3.3 V según su consumo; la versión de prueba lo conmuta por GPIO25.
- **Alimentación confirmada:** ESP32 estándar por cargador negro USB 5 V/2 A; PIR, HC-SR04 y relé desde su pin 5 V. Verificar capacidad de corriente. ESP32-S3 por EP-TA200 USB 5 V/2 A. SG90 por EP-TA800 independiente, 5 V/3 A nominales, con adaptador USB-C a USB-A; verificar tensión real. No unir positivos de fuentes. Montaje sin protoboard confirmado.
- **GND común en baja tensión:** unir todos los GND del lado de 3.3/5 V
  con GND de ESP32, incluido el negativo de la fuente de servo.
- **HC-SR04:** resistencias de 2 kΩ y 3 kΩ confirmadas. Disposición prevista: ECHO → 2 kΩ → nodo GPIO19 → 3 kΩ → GND; 3.0 V teóricos. Orden nominal del diseño; no conectar ECHO directamente.
- **PIR:** OUT → GPIO27, comprobar nivel alto de la salida (≤3.3 V).
- **LDR:** AO → GPIO34; DO sin conectar; alimentación 3V3 según esquema previo, verificar físicamente.
- **Buzzer:** conexión directa GPIO25/GND confirmada; verificar corriente admisible.
- **Relé:** IN1 → GPIO26, IN2 sin usar; módulo probado activo en LOW.
- **Servo SG90:** señal naranja → GPIO23, rojo → +5 V regulados, marrón → GND compartido.
  Pulsos actuales: 1400 us (cerrado), 1600 us (abierto), 700 ms y PWM a cero.
- **HX711:** VCC → 3V3 (si admite 3.3 V), GND → común, DOUT/DT → GPIO32,
  SCK → GPIO33. Barra de carga: rojo → E+, negro → E-, blanco → A-, verde → A+,
  según los colores indicados en el kit. Montar un extremo fijo y otro en plataforma.

La tabla HAL describe exclusivamente el circuito de control de baja tensión. El circuito de potencia de iluminación queda fuera de su alcance.

## Comportamiento esperado del firmware integrado

- PIR + LDR en modo AUTO → relé de iluminación. Se mantiene encendido
  30 segundos desde el último movimiento mientras permanezca oscuro;
  nueva detección reinicia el tiempo. Un retorno de luz lo apaga.
- HC-SR04 cerca de objeto nuevo (≤17 cm tras 2 lecturas; zona libre ≥18 cm)
  → buzzer de 500 ms y evento MQTT.
- Relé admite `AUTO`, `ON`, `OFF`.
- El servo exige orden autenticada y reto fresco; no acepta órdenes antiguas ABRIR/CERRAR.
- Buzzer admite `ON`, `OFF`, `OBJETO`, `AUTORIZADO`, `RECHAZADO`, `PAQUETE` y `PERSONA` (cuatro pitidos de 80 ms por IA).
- HX711: habilitado, publica cuentas RAW y gramos estimados, con tara inicial y factor provisional 385.56 cuentas/g. Requiere referencia reciente y estable antes de ABRIR.

Los umbrales LDR 3000/2500 y distancias 17/18 cm son
valores iniciales para calibración. No existe actualmente un sensor
que confirme que la puerta alcanzó el ángulo ordenado.

## Resultados y alcance de la integración

- El equipo confirmó las pruebas de sensores, actuadores, alimentación independiente, montaje sin protoboard y flujo QR, IA, depósito, bloqueo, Firebase y dashboard.
- La tabla representa los pines del firmware y la alimentación nominal. No documenta mediciones del orden físico del divisor, tensión de LDR/HX711, consumo de buzzer ni corriente del ramal 5 V.
- Las pruebas reportadas no constituyen una evaluación de estabilidad prolongada o exactitud de peso en toda la escala.

Consultar [diagrama eléctrico](diagrama_electrico.md) y [esquema electrónico](esquematico_control.svg).

## Unidades y rangos operativos

| Componente | Unidad | Rango o criterio en el firmware |
|---|---|---|
| PIR | Estado digital | 0 / 1 |
| LDR | ADC de 12 bits | 0–4095; oscuridad ≥3000, claridad ≤2500 |
| HC-SR04 | cm | Cerca ≤17; libre ≥18; no equivale a calibración de distancia |
| HX711 | cuentas RAW y g estimados | -15 a 5000 g admitidos por el filtro; incremento mínimo 20 g |
| Relé | Estado digital | 0 / 1 (activo LOW) |
| Buzzer | ms | 80, 150, 500 o 1000 por pulso según evento |
| SG90 | µs de PWM | 1400 cierre / 1600 apertura; 50 Hz, 700 ms y PWM a cero |
| Cámara | BMP 24 bits | 320 × 240; vista previa 96 × 72 |

Valores nominales de configuración. La tabla distingue los estados ordenados de mediciones físicas.
