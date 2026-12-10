# Hardware — OmniDock

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `README.md`  
> **Objetivo:** Índice de la carpeta de hardware y lista de componentes.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

| Archivo | Qué tiene |
|---|---|
| [`esquematico.png`](esquematico.png) | Diagrama de conexiones: cada componente, su GPIO, los rieles de 5 V / 3.3 V / GND y los capacitores |
| [`InstruccionesArmado.md`](InstruccionesArmado.md) | Armado piso por piso dentro de la carcasa (P1 → P4) |
| [`stl/`](stl/) | Las 8 piezas de la carcasa listas para imprimir y su guía de impresión |

Las vistas de la carcasa armada y el diagrama 3D del cableado están en [`../media/`](../media/).

## Componentes

- **ESP32 DevKit V1** (control) y **Freenove ESP32-S3 CAM** (foto del billete por Wi-Fi).
- **5 barreras infrarrojas** (LED IR negro de 5 mm + fototransistor transparente):
  - 4 en el riel de monedas, entre las ventanas de $1, $2, $5 y $10 (GPIO 13, 14, 26, 34): LED con 100 Ω, receptor con 100 kΩ.
  - 1 en la ranura de billetes (GPIO 32, ADC): LED con 100 Ω, receptor con 10 kΩ y 100 nF.
- **Motor TT + puente H L298N** (GPIO 18, 19, 21) para jalar o devolver el billete.
- **3 LED blancos** para la foto (GPIO 23, prenden con 0).
- **Lector de huella AS608** (UART2: GPIO 4 y 5, a 3.3 V).
- **Servo MG90S** del seguro (GPIO 2) y **reed switch MC-38** de la puerta (GPIO 15).
- **DFPlayer Mini + bocina** (UART1: GPIO 27 con 1 kΩ y GPIO 25).
- **Energía:** cargador de 5 V / 3 A con clema y 1000 µF; el riel de 3.3 V sale del pin 3V3 de la ESP32. Todos los GND unidos.
