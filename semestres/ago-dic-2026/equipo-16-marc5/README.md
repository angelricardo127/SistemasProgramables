# M.A.R.C-5 — Manipulador Articulado Robótico Colaborativo de 5 Ejes

**Semestre:** ago-dic-2026  
**Materia:** Sistemas Programables — ISC TecNM León  
**Docente:** Tapia Ibarra Ma. Verónica  

### Integrantes del Equipo
| Nombre | Matrícula | Rol en el Proyecto | GitHub |
|--------|-----------|--------------------|--------|
| Silva Sánchez Enrique | 23240035 | 🔧 Firmware ESP-IDF, ROS 2 & 🔩 Hardware | @enriquesilva1012 |
| Hernández Hernández José Manuel | 23240073 | ⚙️ Integración de Espacio de Trabajo & Pruebas | @Punisher |
| Sepúlveda Becerra Frida Paulina | 23240043 | 📝 Documentación Técnica, Diagramas & Git | @Frida-Sepulveda |

---

## 📌 Descripción General

* **¿A quién ayuda este proyecto?** A operadores industriales, así como a pequeñas y medianas empresas que buscan asistir sus líneas de ensamblaje o clasificación sin necesidad de automatizar el proceso por completo.
* **¿Qué problema resuelve?** Mitiga los riesgos ergonómicos y lesiones derivadas de tareas repetitivas de pick-and-place (toma y colocación) en jornadas continuas.
* **¿Cómo lo resuelve?** Implementa un brazo robótico articulado de 5 grados de libertad con pinza capaz de recoger tres cubos de 30 mm y construir una pila vertical de forma autónoma. Combina planificación de trayectorias por etapas en **ROS 2 Humble / MoveIt 2** con ejecución determinística en tiempo real sobre un microcontrolador **ESP32** mediante enlace serial USB.

---

## 🏗️ Arquitectura del Sistema

El sistema opera bajo una arquitectura determinística de dos capas comunicadas por **USB serie a 115 200 bit/s** (alcance final autorizado sin dependencia de nube ni visión artificial):

1. **Capa de Planificación y Gemelo Digital (PC — ROS 2 Humble):** Carga el modelo cinemático (`URDF`/`SRDF`), valida colisiones en **MoveIt 2 / MoveIt Task Constructor (MTC)**, interpola los tramos mediante polinomios quínticos de Hermite y precarga los segmentos verificados con `CRC` hacia el microcontrolador.
2. **Capa de Ejecución en Tiempo Real (ESP32 DevKit V1 — ESP-IDF):** Almacena la trayectoria completa en memoria local (hasta 16 384 segmentos) y genera los pulsos `STEP/DIR` mediante el periférico `GPTimer`, las señales `PWM` (50 Hz) mediante `LEDC` y el conteo de pasos por hardware con `PCNT`.

![Arquitectura del Sistema](hardware/ArquitecturaSistema.jpg)

---

## 🛠️ Hardware y Materiales

| # | Componente | Tipo | Cantidad | Función en el Prototipo | Costo aprox. MXN |
|---|-----------|------|----------|-------------------------|-----------------|
| 1 | ESP32 DevKit V1 | Microcontrolador | 1 | Precarga de trayectorias y generación de pulsos | $120 |
| 2 | Motor NEMA 17 (17HS8401S / corto) | Actuador | 4 | Movimiento de ejes J0 (base), J1 (hombro), J2 (codo) y J3 (inclinación) | $660 |
| 3 | Driver TMC2209 | Potencia / Control | 4 | Control de motores paso a paso en micropaso 1/16 | $200 |
| 4 | Servomotor MG996R | Actuador | 2 | Giro de muñeca (J4) y apertura/cierre de pinza | $150 |
| 5 | Reductores planetarios (25:1) | Mecánico | 4 | Reducción en dos etapas (5:1 × 5:1) impresa en 3D | $80 |
| 6 | Estructura, base cónica y tubos | Mecánico | 1 conj. | Piezas impresas en PETG y tubos estructurales (50 mm y 70 mm) | $100 |
| 7 | Fuentes de alimentación (24 V y 6 V) | Energía | 2 | 24 V CC para drivers TMC2209 y 6 V CC externos para servos | $250 |
| 8 | Cubos de prueba (30 mm) | Carga | 3 | Piezas de manipulación para apilado vertical | $15 |
| **Total** | | | | | **$1,575 MXN** *(sin laptop)* |

### Diagrama de Conexiones
![Diagrama de conexiones](hardware/DiagramaConexiones.jpg)

---

## 📋 HAL — Hardware Abstraction Layer

| # | Eje / Función | Actuador / Módulo | Pin ESP32 | Protocolo / Señal | Rango Válido |
|---|--------------|-------------------|-----------|-------------------|--------------|
| 1 | **J0** · Giro de base | NEMA 17 + TMC2209 | `GPIO33` (STEP), `GPIO25` (DIR) | Pulsos digitales (1/16) | `-180°` a `+180°` |
| 2 | **J1** · Hombro | NEMA 17 + TMC2209 | `GPIO26` (STEP), `GPIO27` (DIR) | Pulsos digitales (1/16) | `-120°` a `+120°` |
| 3 | **J2** · Codo | NEMA 17 + TMC2209 | `GPIO14` (STEP), `GPIO32` (DIR) | Pulsos digitales (1/16) | `-150°` a `+150°` |
| 4 | **J3** · Inclinación | NEMA 17 corto + TMC2209 | `GPIO19` (STEP), `GPIO18` (DIR) | Pulsos digitales (1/16) | `-90°` a `+90°` |
| 5 | **J4** · Giro de mano | Servo MG996R | `GPIO21` (PWM) | PWM 50 Hz (`1 500 µs` = 90°) | `0°` a `180°` |
| 6 | **Pinza** · Apertura/cierre | Servo MG996R | `GPIO22` (PWM) | PWM 50 Hz (`1 626`–`2 167 µs`) | `0°` a `70°` (modelo) |
| 7 | **ENN** · Habilitación | 4× TMC2209 (común) | `GPIO23` | Digital (`LOW` activo / `HIGH` reposo) | `0` / `1` |
| 8 | **Enlace PC ↔ ESP32** | UART0 / USB | `TX0` / `RX0` | Serial con verificación CRC | `115 200 bit/s` |

---

## 💻 Software, Instalación y Ejecución

El software de control está organizado en los paquetes de ROS 2 (`marc5_apilado_mtc` y `marc5_driver`) y el firmware en C para ESP-IDF.

### Requisitos Previos
* Ubuntu 22.04 con **ROS 2 Humble** y **MoveIt 2** (`moveit_task_constructor`).
* Python 3.10+ con dependencias instaladas:
  ```bash
  pip install -r servidor/requirements.txt

### Modo simulación (gemelo digital en RViz2)
ros2 launch marc5_apilado_mtc apilado.launch.py mode:=sim

### Modo físico (conexión USB-UART con ESP32)
ros2 launch marc5_apilado_mtc apilado.launch.py mode:=esp32 port:=/dev/ttyACM0

---

### Firmware ESP32 (ESP-IDF en C — corre en la placa)

| Librería / Periférico | Uso |
|-----------------------|-----|
| `driver/gptimer` | Temporizador de hardware para generación precisa de pulsos `STEP` |
| `driver/ledc` | Generación de señales `PWM` a 50 Hz para servomotores MG996R (J4 y pinza) |
| `driver/pulse_cnt` (`PCNT`) | Conteo por hardware de flancos en líneas `STEP` para estimación articular |
| `driver/gpio` | Control digital de dirección (`DIR`) y habilitación de drivers (`ENN`) |
| `driver/uart` | Comunicación serial USB-UART a 115 200 bit/s con verificación CRC |

### Librerías y paquetes en PC (ROS 2 Humble / Python — corren en Ubuntu)

| Librería / Paquete | Versión | Uso |
|--------------------|---------|-----|
| `rclpy` / `ROS 2` | Humble | Comunicación de nodos, servicios (`/confirm_home`, `/stop`) y acciones |
| `moveit_task_constructor` | Humble | Planificación cinemática por etapas (toma, traslado y colocación) |
| `pyserial` | ≥ 3.5 | Transporte serial USB-UART y precarga por lotes con CRC al ESP32 |
| `numpy` | ≥ 1.24 | Interpolación polinomial quíntica de Hermite y cuantización a pulsos |
| `PyYAML` | ≥ 6.0 | Lectura de coordenadas de estaciones (`apilado.yaml`) y límites articulares |

---

## 🎥 Demostración

**Video demostrativo (YouTube):** [▶️ Ver video]
https://youtu.be/TKl-KPCkeFw

**Reporte técnico final: (docs/Reporte_Proyecto_Final_M.A.R.C-5.pdf)
Incluye los roles individuales, desarrollo y conclusiones por integrante.

---

## ⚠️ Retos Técnicos Resueltos
Interferencia electromagnética y alimentación en servos: Al operar cerca del tendido de 24 V, los servos MG996R presentaban vibraciones erráticas y caídas de tensión al moverse simultáneamente. Se resolvió separando señales y potencia mediante pares trenzados UTP y manteniendo J4 fijo a 90° durante el ciclo de apilado.

Desviación en trayectorias rectas: En las primeras pruebas cartesianas la pinza descendía ~10 mm por debajo de lo previsto. Se calibraron las cotas reales en el archivo URDF y se añadieron puntos intermedios con interpolación quíntica de Hermite.

Calibración de reducción y micropaso: Se ajustó la escala del driver a 80 000 pulsos por vuelta articular (200 pasos×16 micropasos×25 de reducción 200 pasos×16 micropasos×25 de reducción), eliminando desfases angulares en la base J0 y calentamiento en el hombro J1.


---
*Sistemas Programables · ISC TecNM León · ago-dic-2026*