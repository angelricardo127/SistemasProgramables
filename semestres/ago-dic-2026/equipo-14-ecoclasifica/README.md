# EcoClasifica

Bote de basura inteligente que **clasifica residuos con visión artificial** (papel, plástico, metal u otros) y gira una tapa para dejar abierto solo el compartimento correcto.

**Materia:** Sistemas Programables · ISC TecNM León · ago-dic-2026
**Equipo 14:** Franco Torres Rodríguez (23240410) · Ariel Carolina Tiquet Andrade (23241131)

---

## 1. ¿Qué hace?

La persona pone su basura sobre la tapa del bote. Una cámara toma la foto, un servidor con un modelo de IA la clasifica y el bote gira la tapa para abrir solo el compartimento de ese material. Una pantalla le dice a la persona qué tipo de basura detectó, y un buzzer avisa cuándo puede tirarla.

## 2. Arquitectura y flujo

```
 ┌───────────────────────────┐      ┌─────────────────────────┐      ┌───────────────────────────┐
 │ ESP32 WROVER (cámara)     │      │ Laptop                  │      │ ESP32 DevKitC V4          │
 │ HC-SR04 · relé · LCD      │◄────►│ Mosquitto (MQTT)        │◄────►│ servo MG995 · seguidor de │
 │ cámara OV2640             │ WiFi │ Servidor Python + IA    │ WiFi │ línea · buzzer            │
 └───────────────────────────┘      └─────────────────────────┘      └───────────────────────────┘
```

**Flujo completo**

1. **Reposo.** La LCD dice "Pon tu basura sobre la tapa de abajo". El HC-SR04 mide la distancia a la tapa vacía como referencia.
2. **Movimiento.** Si la distancia cambia más del umbral, espera **2 s de quietud**. Si la mano se retira o hay otro movimiento, reinicia la espera.
3. **Flash.** El relé enciende el foco **3 s** antes de la foto.
4. **Foto.** La cámara toma la foto, apaga el flash y la publica por MQTT. La LCD dice "Foto tomada, retira tu basura".
5. **Clasificación.** El servidor recibe la foto, la clasifica con el modelo y publica un **código del 0 al 3**.
6. **Resultado.** La LCD muestra el mensaje del código (por ejemplo, "Tu basura es papel") durante 5 s.
7. **Mecanismo.** La DevKit gira la tapa hasta el sector del código. Al llegar, suena el buzzer y se abre una **ventana de 5 s** para tirar la basura a mano por el único hueco abierto.
8. **Regreso.** La tapa gira hacia atrás hasta que el seguidor de línea detecta el borde del hueco; en ese punto se reescribe la posición como cero.
9. **Listo.** La DevKit publica "listo" y la cámara vuelve al reposo.

**Códigos de clase**

| Código | Clase | Sector (sentido horario desde las 6 en punto) | Mensaje en la LCD |
|---|---|---|---|
| 0 | otros · poca confianza (menos de 0.60) · error | default (cerrado, la tapa no se mueve) | No pude reconocerlo |
| 1 | papel | sector 1 (9 h) | Tu basura es papel |
| 2 | plástico | sector 2 (12 h) | Tu basura es plástico |
| 3 | metal | sector 3 (3 h) | Tu basura es metal |

---

## 3. Hardware

### 3.1 Placas y componentes

| Placa | Rol | Sensores | Actuadores |
|---|---|---|---|
| ESP32 DevKitC V4 (38 pines) | Mecanismo (dentro del bote) | Seguidor de línea IR digital | Servo MG995 de rotación continua · buzzer activo |
| ESP32 WROVER DEV v1.6 (con cámara OV2640) | Cámara (estructura tipo linterna sobre el bote) | HC-SR04 · LCD I2C 1.3" (SH1106) | Relé + foco de 127 V (flash) |

### 3.2 Mecanismo

- Tapa circular **giratoria de 3/4** con un **hueco de 1/4 (90°)** sobre un bote de **4 sectores** de 90°: el default (cubierto, aloja la electrónica), papel, plástico y metal.
- El **servo MG995 es de rotación continua**: no se le indica un ángulo, así que las posiciones se logran **por tiempo** (`T_SECTOR_MS` en `config`).
- Para que el tiempo no acumule error, el **seguidor de línea** mira por debajo de la tapa blanca, pegado al borde entre el sector default y el sector 3. Sin cinta: el **borde del hueco** es la referencia. Al regresar, cuando el sensor pasa de ver tapa blanca a ver vacío, la posición se reescribe como cero.
- Al regresar desde el sector 3, el sensor ya está en el borde del hueco, así que se ignora el primer cambio de lectura.
- Al encender, la DevKit hace un **homing**: gira hasta encontrar el borde.

### 3.3 Alimentación y seguridad

- El MG995 usa **fuente externa de 5 a 6 V** (2 A o más) con el GND unido al de la ESP32.
- La cámara requiere 5 V estables (1 A o más).
- El ECHO del HC-SR04 lleva **divisor de voltaje** (5 V a 3.3 V).
- El foco del flash es de **127 V**: portalámparas fijo y cubierto, terminales del relé protegidas y cables de potencia separados de los de señal.

---

## 4. Tabla HAL

| # | Componente | Tipo | Placa | Pin | Tópico publicación | Tópico suscripción | Unidad | Rango |
|---|---|---|---|---|---|---|---|---|
| 1 | HC-SR04 | Sensor | Cámara | TRIG GPIO14 · ECHO GPIO33 | `ecoclasifica/sensor/distancia` | — | cm | 2–400 |
| 2 | Seguidor de línea IR | Sensor | DevKit | GPIO35 | `ecoclasifica/sensor/linea` | — | 0/1 | tapa / vacío |
| 3 | LCD I2C 1.3" (SH1106) | Pantalla (cuenta como sensor) | Cámara | SDA GPIO13 · SCL GPIO15 | — | `ecoclasifica/ia/clase` | código | 0–3 |
| 4 | Servo MG995 continuo | Actuador | DevKit | GPIO18 | — | `ecoclasifica/ia/clase` · `ecoclasifica/actuador/servo/cmd` | código | 0–3 |
| 5 | Buzzer activo | Actuador | DevKit | GPIO26 | — | `ecoclasifica/actuador/buzzer/cmd` | 0/1 | apagado / encendido |
| 6 | Relé + foco 127 V | Actuador | Cámara | GPIO32 | — | `ecoclasifica/actuador/rele/cmd` | 0/1 | apagado / encendido |
| 7 | Cámara OV2640 | Cámara | Cámara | pines fijos de la placa (ver `firmware/cam/camara.py`) | `ecoclasifica/cam/frame` | — | JPEG | SXGA 1280×1024 |

---

## 5. Comunicación MQTT

Broker **Mosquitto** local con usuario y contraseña. Cada dispositivo usa un **ID de cliente distinto** (`ecoclasifica_cam`, `ecoclasifica_mecanismo`, `ecoclasifica_servidor`); si se repite, el broker desconecta al otro.

| Tópico | De → A | Contenido |
|---|---|---|
| `ecoclasifica/cam/frame` | Cámara → servidor | foto JPEG (bytes) |
| `ecoclasifica/ia/clase` | Servidor → cámara y DevKit | entero 0–3 |
| `ecoclasifica/ia/decision` | Servidor → dashboard | JSON `{"clase", "confianza", "codigo"}` |
| `ecoclasifica/mecanismo/listo` | DevKit → cámara | `1` al terminar el ciclo |
| `ecoclasifica/sensor/distancia` | Cámara → broker | cm |
| `ecoclasifica/sensor/linea` | DevKit → broker | 0/1 |
| `ecoclasifica/actuador/rele/cmd` | manual → cámara | 0/1 |
| `ecoclasifica/actuador/buzzer/cmd` | manual → DevKit | 0/1 |
| `ecoclasifica/actuador/servo/cmd` | manual → DevKit | 0 = ir a cero, 1–3 = ciclo a ese sector |

**Tiempos** (configurables en `config`): quietud 2 s · flash 3 s · resultado en LCD 5 s · ventana para tirar la basura 5 s · espera máxima del código 20 s · espera máxima de "listo" 30 s.

---

## 6. Estructura del repositorio

```
equipo-14-ecoclasifica/
├── firmware/
│   ├── main.py                  ← DevKit (mecanismo)
│   ├── red.py                   ← compartido: se sube a las dos placas
│   ├── config_ejemplo.py        ← plantilla (copiar a config.py)
│   ├── hal/                     ← DevKit: servo_continuo, linea, buzzer
│   ├── cam/                     ← WROVER: main_cam, camara, hc_sr04, pantalla, rele, sh1106
│   └── pruebas/                 ← scripts de calibración y de banco
├── servidor/
│   ├── mqtt_bridge.py
│   ├── requirements.txt
│   ├── ia/                      ← clasificador.py, ecoclasifica.keras, class_names.json
│   └── pruebas/                 ← simulador_clase.py
├── firebase/                    ← reglas.json, esquema.md
├── hardware/                    ← esquematico.png, fotos/
├── docs/                        ← reporte_final.pdf, img/
└── README.md
```

**Qué se sube a cada placa**

| Placa | En la raíz de la placa | En una carpeta |
|---|---|---|
| DevKit | `main.py`, `red.py`, `config.py` | `hal/` (con `__init__.py`) |
| WROVER | `main.py` (**es `cam/main_cam.py` renombrado**), `red.py`, `config.py` | `/cam/`: `camara.py`, `hc_sr04.py`, `pantalla.py`, `rele.py`, `sh1106.py` |

---

## 7. Instalación y uso

**Requisitos**

- Python **3.11** en la laptop (servidor).
- Mosquitto 2.x con usuario y contraseña.
- Thonny, y MicroPython en las dos placas. En la WROVER, un firmware con el módulo 

**1. Mosquitto** (`mosquitto.conf`):

```
listener 1883 0.0.0.0
allow_anonymous false
password_file <ruta>\passwd
```

El usuario se crea con `mosquitto_passwd -c passwd <usuario>`. El puerto 1883 debe estar abierto en el firewall.

**2. Servidor** (desde `servidor/`):

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
set MQTT_PASS=<tu_clave>
python ia\clasificador.py
```

Variables opcionales: `MQTT_BROKER` (por defecto `localhost`) y `MQTT_USER` (por defecto `admin`). Debe mostrar `Modelo listo` y `MQTT conectado`.

**3. Firmware**

1. Copia `firmware/config_ejemplo.py` como `config.py` y llena la red WiFi (2.4 GHz), la IP de la laptop (`ipconfig`) y el usuario y la contraseña de MQTT. Ese archivo **no se sube al repositorio**.
2. Sube a cada placa los archivos de la tabla de la sección 6.
3. Enciende primero Mosquitto y el servidor; luego la DevKit (hace el homing) y por último la cámara.

**Pruebas manuales**

```
mosquitto_sub -h <ip> -u <usuario> -P <clave> -t "ecoclasifica/#" -v
mosquitto_pub -h <ip> -u <usuario> -P <clave> -t ecoclasifica/actuador/servo/cmd -m 2
```

`simulador_clase.py` sustituye al servidor de IA en pruebas de escritorio: guarda cada foto y responde un código.

---

## 8. Configuración de la cámara

Resolución **SXGA (1280×1024)**, calidad JPEG 10, reloj de la cámara a **10 MHz** y 3 frames de calentamiento (constantes `CAM_*` en `config`). Con UXGA o con el reloj a 20 MHz, junto con WiFi y relé, la captura se desbordaba (`cam_hal: EV-EOF-OVF`) y la placa llegaba a colgarse. El modelo reduce la imagen a 224×224, por lo que SXGA conserva detalle de sobra.

## 9. Modelo de IA

Clasificador de imágenes basado en **MobileNetV2** (transferencia de aprendizaje), entrenado en Google Colab con **Keras 3** y guardado como `ecoclasifica.keras`. Clases: `metal`, `otros`, `papel`, `plastico` (orden de `class_names.json`).

- Entrada de 224×224. El modelo **ya incluye el preprocesado**, así que recibe la imagen cruda (0–255).
- El servidor traduce la clase por nombre al código del bote. Con confianza menor a **0.60**, o ante un error, responde el código 0.

## 10. Firebase y dashboard

En el dashboard se guardan: Métricas para cada clasificación, últimos 10 registros, con clasificació, hora y fecha.

Las reglas de `firebase/reglas.json` permiten la lectura pública del nodo `ecoclasifica` y bloquean la escritura desde clientes; el servidor escribe con credenciales de administrador.

---

## 11. Pruebas

Se probó cada módulo por separado antes del montaje en el bote, y luego el sistema completo:

- Seguidor de línea frente a la tapa y al hueco, con calibración del potenciómetro.
- Servo continuo: punto neutro y tiempos de giro a cada sector.
- Buzzer, LCD I2C, HC-SR04 (con su divisor) y relé con el foco.
- Fotos con flash y resoluciones de cámara (selección de SXGA).
- Mecanismo con comandos manuales por MQTT (vuelve al cero sin desfase).
- Servidor de IA con fotos reales del montaje.
- Flujo completo de las dos placas con el servidor, incluido el aviso "listo".

## 12. Limitaciones y trabajo futuro

- Las posiciones del servo se logran por tiempo; la velocidad depende del voltaje y de la carga. El seguidor de línea corrige el cero en cada regreso, pero no durante el recorrido.
- El HC-SR04 detecta cambios de distancia (la mano), no el objeto: un papel delgado casi no los cambia.
- La precisión del modelo depende de la luz, del fondo y de la posición del objeto.
- Mejoras posibles: reentrenar con fotos tomadas en el propio montaje, calibración automática de tiempos y un reinicio automático de la cámara si se congela.

## 13. Video
https://youtu.be/w0G0EOtG4ZY?feature=shared

## 14. Equipo

| Rol | Integrante |
|---|---|
| Firmware ESP32 y hardware | Franco Torres Rodríguez |
| Modelo de IA y hardware | Ariel Carolina Tiquet Andrade |

## 15. Seguridad y créditos

- Las credenciales reales **no están en el repositorio**: `config.py` y la clave de la cuenta de servicio de Firebase están en `.gitignore`.
- `sh1106.py`: driver de terceros; conserva su licencia y autor en la cabecera del archivo.