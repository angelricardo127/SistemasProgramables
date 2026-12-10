# 🔌 Guía Completa de Ensamblaje y Cableado — OmniDock

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `InstruccionesArmado.md`  
> **Objetivo:** Armado mecánico y eléctrico de la alcancía, piso por piso.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

Esta guía documenta el armado mecánico y eléctrico de **OmniDock** con los valores probados en hardware, piso por piso (`P1 → P2 → P3 → P4`).

- Diagrama de conexiones: [`esquematico.png`](esquematico.png). Dónde va cada pieza dentro de la carcasa: [`../media/armado_3D_carcasa.png`](../media/armado_3D_carcasa.png).
- Piezas para imprimir: [`stl/`](stl/).

---

## 📋 Resumen Rápido de Pines (ESP32 DevKit V1 Principal)

| Subsistema | Componente | Pin ESP32 | Alimentación | Notas / Circuito probado |
|---|---|---|---|---|
| **Monedas** | Barrera 0 — antes de la ventana de $1 | **GPIO 13** (`D13`) | `3.3 V` (`3V3`) | LED IR negro con **100 Ω** a `3.3 V`; receptor transparente con **100 kΩ** a `3.3 V` |
| **Monedas** | Barrera 1 — entre $1 y $2 | **GPIO 14** (`D14`) | `3.3 V` (`3V3`) | LED IR negro con **100 Ω** a `3.3 V`; receptor transparente con **100 kΩ** a `3.3 V` |
| **Monedas** | Barrera 2 — entre $2 y $5 | **GPIO 26** (`D26`) | `3.3 V` (`3V3`) | LED IR negro con **100 Ω** a `3.3 V`; receptor transparente con **100 kΩ** a `3.3 V` |
| **Monedas** | Barrera 3 — entre $5 y $10 | **GPIO 34** (`D34`) | `3.3 V` (`3V3`) | LED IR negro con **100 Ω** a `3.3 V`; receptor transparente con **100 kΩ** a `3.3 V` |
| **Billetes** | Barrera IR Ranura de Billetes | **GPIO 32** (`D32`) | `3.3 V` (`3V3`) | LED IR negro con **100 Ω** a `3.3 V`; receptor transparente con **10 kΩ** a `3.3 V` (`ADC1`). Medido: sin billete ≈ 0.7–0.9 V, con billete ≈ 2.6 V |
| **Billetes** | Driver L298N (`IN1` / `IN2` / `ENA`) | **GPIO 18 / 19 / 21** | `5 V` en bornes `12V` y `5V` | Quitar el jumper de `ENA` y el de `5V-EN` |
| **Bóveda** | Sensor Magnético Puerta (Reed MC-38) | **GPIO 15** (`D15`) | `GND` | Un cable a `D15` y el otro a `GND` (usa `PULL_UP` interno) |
| **Bóveda** | Servomotor Seguro (MG90S) | **GPIO 2** (`D2`) | `5 V` | Cerrado/trabado = `duty 77`; Abierto = `duty 26` |
| **Huella** | Lector Biométrico AS608 (`TX` / `RX`) | **GPIO 4 / 5** (`D4` / `D5`) | `3.3 V` (`3V3`) | `TX` del AS608 → `D4`; `RX` del AS608 → `D5`; `V` → `3.3 V`; `GND` → `GND` (`VA`, `TCH`, `D+`, `D-` libres) |
| **Audio** | DFPlayer Mini (`RX` / `TX`) | **GPIO 27 / 25** (`D27` / `D25`) | `5 V` + cap `100 µF` | `D27` → **1 kΩ** → `RX` (Pin 2); `D25` ← `TX` (Pin 3); Pin 1 a `5 V`; Pin 7 a `GND` |
| **Cámara** | Freenove ESP32-S3 CAM + 3 LEDs blancos | Wi-Fi (`/stream` y `/capture`) | `5 V` | Pin `5V` y `GND` a la fuente. LED blancos en **GPIO 23**: cada uno con **220 Ω** a `5 V` y las patas negativas a `D23` (prenden con `0`) |

---

## PASO 1: Zócalo Electrónico y Rieles de Energía (`01_P1_zocalo.stl`)

Coloca las **dos protoboards de 830 puntos juntas** (`165 × 110 mm`) dentro del marco del zócalo `P1` *(no despegues todavía la cinta adhesiva de abajo hasta terminar todas las pruebas)*.

### 1.1 Organización de los rieles de las protoboards (para no mezclar `5 V` con `3.3 V`)
1. **Rieles AZULES (`-`) = `GND` COMÚN:**
   * Une con cables puente **todas las líneas azules (`-`)** de las dos protoboards. Aquí se conectan absolutamente todos los `GND`.
2. **Riel ROJO 1 (`+` de la protoboard delantera) = `+5 V` (Potencia):**
   * Pasa el cable de tu **fuente/cargador de `5 V / 3 A`** por la ranura izquierda del zócalo `P1` y hazle un **nudo por dentro** (para que un jalón no desconecte nada).
   * Conecta el cable **`+5 V`** al **Riel ROJO 1** y el cable **`-`** al **Riel AZUL (`GND`)**.
3. **Riel ROJO 2 (`+` de la protoboard trasera) = `+3.3 V` (Sensores):**
   * Conecta un cable desde el pin **`3V3`** de la ESP32 principal hacia este **Riel ROJO 2**. *(Nunca conectes `5 V` a este riel).*

### 1.2 Componentes que van clavados en las protoboards (`P1`)
1. **ESP32 DevKit V1 (Principal):**
   * Pin **`VIN` (o `5V`)** → **Riel ROJO 1 (`+5 V`)**, solo en el armado final. Mientras la tengas conectada por USB, deja este cable desconectado.
   * Pin **`GND`** → **Riel AZUL (`GND`)**.
   * Pin **`3V3`** → **Riel ROJO 2 (`+3.3 V`)**.
2. **DFPlayer Mini (con la ranura microSD apuntando hacia arriba):**
   * **Pin 1 (`VCC`, arriba a la izquierda):** → **Riel ROJO 1 (`+5 V`)**.
   * **Pin 7 (`GND`, penúltimo abajo a la izquierda):** → **Riel AZUL (`GND`)**.
   * **Capacitor electrolítico de `100 µF`** (el de `1000 µF` va en la clema del cargador): clavado justo al lado del DFPlayer entre el **Riel ROJO 1 (`+5 V`)** y el **Riel AZUL (`GND`)** (pata con franja `-` al azul `GND`).
   * **Pin 2 (`RX`, segundo a la izquierda):** → resistencia de **`1 kΩ`** → pin **`D27`** de la ESP32.
   * **Pin 3 (`TX`, tercero a la izquierda):** → directo al pin **`D25`** de la ESP32.
   * **Pin 6 (`SPK_1`) y Pin 8 (`SPK_2`):** → 2 cables largos que subirán por el ducto trasero derecho hasta la bocina en `P4`.
   * **Tarjeta microSD (FAT32):** insertada con la carpeta `/mp3/` y los audios `0001.mp3` a `0013.mp3`.
3. **Resistencias de las 5 barreras IR (en la protoboard trasera, conectadas al Riel ROJO 2 de `+3.3 V`):**
   * **4 barreras de monedas (`D13, D14, D26, D34`):**
     * Clava **4 resistencias de `100 Ω`** desde el **Riel ROJO 2 (`+3.3 V`)** a 4 filas libres; de ahí saldrán los 4 cables positivos para los **4 LEDs IR negros** del riel `P4b`.
     * Clava **4 resistencias de `100 kΩ`** desde el **Riel ROJO 2 (`+3.3 V`)** a 4 filas libres conectadas a **`D13`**, **`D14`**, **`D26`** y **`D34`**; de ahí saldrán los 4 cables de señal para los **4 fototransistores transparentes** del riel `P4b`.
   * **1 barrera de la ranura de billetes (`D32`):**
     * Clava **1 resistencia de `100 Ω`** desde el **Riel ROJO 2 (`+3.3 V`)** a una fila libre; de ahí sube el cable para el **LED IR negro** de la ranura de billetes en `P3`.
     * Clava **1 resistencia de `10 kΩ`** desde el **Riel ROJO 2 (`+3.3 V`)** a una fila conectada a **`D32`**; de ahí sube el cable de señal para el **fototransistor transparente** de la ranura de billetes en `P3`. Con `100 kΩ` el receptor se satura y el billete casi no cambia el voltaje.
     * Pon un capacitor de **`100 nF`** de `D32` a `GND`. En las barreras de monedas **no** va capacitor: una moneda rodando corta el haz solo 0.8–4 ms.

---

## PASO 2: Bóveda y Puerta (`02_P2_boveda.stl` + `03_P2b_puerta.stl`)

> **¡IMPORTANTE!** La puerta con su tornillo bisagra `M3 × 50 mm` debe montarse en la bóveda **antes** de poner el piso `P3` encima, porque `P3` tapa la cabeza del tornillo `M3 × 50`.

1. **Reed Switch MC-38 (`D15`) e Imán:**
   * Mete el **imán** por el costado izquierdo del bolsillo inferior de la puerta (`03_P2b_puerta.stl`) con una gota de pegamento.
   * Mete el **Reed Switch MC-38** a presión en el bolsillo del piso de la bóveda (`02_P2_boveda.stl`), detrás del umbral frontal.
   * Pasa sus 2 cables por la ventana alta del ducto trasero derecho hacia `P1`: un cable al **Riel AZUL (`GND`)** y el otro al pin **`D15`** de la ESP32.
2. **Montaje de la Puerta:**
   * Presenta la puerta `03_P2b_puerta.stl` en su marco izquierdo y mete desde arriba el tornillo **`M3 × 50 mm`** pasando por los nudillos hasta roscar la punta en el nudillo inferior.
3. **Servomotor MG90S (`D2`):**
   * Coloca el servo en la mampara derecha de la bóveda y fíjalo con los **2 pisadores (`pisadores_servo_x2`)** y **2 tornillos M3 × 10 mm**.
   * Con el servo en posición **CERRADO (`duty = 77`)**, coloca su bracito plástico atravesado trabando el gancho en L de la puerta (al abrir en `duty = 26` debe girar liberando la puerta sin chocar).
   * Pasa sus 3 cables por la ventana alta del ducto hacia `P1`:
     * Cable **Rojo** → **Riel ROJO 1 (`+5 V`)**.
     * Cable **Café/Negro** → **Riel AZUL (`GND`)**.
     * Cable **Naranja/Amarillo** → pin **`D2`** de la ESP32.
4. **Atornillar `P2` sobre `P1`:**
   * Coloca la bóveda `P2` sobre el zócalo `P1` y atornilla **4 tornillos M3 × 10 mm** desde adentro del piso de la bóveda.

---

## PASO 3: Módulo de Billetes y Cámara (`04_P3_billetes.stl`)

1. **Bisel de la ranura (`P3c_bisel_ranura`, braille `"billete"`):**
   * Atorníllalo por fuera del frente de `P3` con **2 tornillos M3 × 10 mm**.
2. **5.ª Barrera IR — Ranura de Billetes (`D32`, `100 Ω` y `10 kΩ`):**
   * **Abajo (en el orificio de `Ø 8 mm` de la plataforma, `x = -25, z = 66`):** coloca el **fototransistor transparente** mirando hacia arriba, al ras del piso para que el billete no se atore. Su pata negativa (`-`) va a `GND` y su pata positiva (`+`) baja por el ducto a la fila de **`D32` + resistencia de `10 kΩ` (`3.3 V`)**.
   * **Arriba (en el soporte interior de la pared frontal, `x = -25, y = 30`):** fija el **LED IR negro** apuntando directo hacia abajo al orificio. Su pata positiva (`+`) baja a la **resistencia de `100 Ω` (`3.3 V`)** y su pata negativa (`-`) a `GND`.
3. **Motor TT con llanta y Puente H L298N (`D18, D19, D21`):**
   * Fija el motor amarillo con la **abrazadera en U (`abrazadera_motor`)** y **2 tornillos M3 × 10 mm**.
   * Atornilla el **L298N** en sus 4 postes derechos con **4 tornillos M3 × 10 mm**.
   * Conecta los 2 cables del motor a **`OUT1` y `OUT2`** (en el orden ya probado donde `PULL` mete el billete y `REJECT` lo expulsa).
   * Baja los cables del L298N por el ducto hacia `P1`:
     * Bornera **`12V`** → **Riel ROJO 1 (`+5 V`)**.
     * Bornera **`GND`** → **Riel AZUL (`GND`)**.
     * Bornera **`5V`** → **Riel ROJO 1 (`+5 V`)**, con el jumper `5V-EN` quitado (con 5 V de entrada el regulador del L298N no alcanza).
     * Pines (sin el jumper de `ENA`): **`IN1 → D18`**, **`IN2 → D19`**, **`ENA → D21`**.
4. **Cámara Freenove ESP32-S3 CAM + 3 LEDs Blancos:**
   * Fija la **ESP32-S3 CAM** acostada junto a la pared divisoria de las monedas (donde enfoca de frente la zona en que la llanta detiene el billete).
   * Coloca los **3 LEDs blancos** iluminando de forma pareja el área del billete (si ves brillo espejo en el billete, ponles cinta mate o papel blanco encima como difusor).
   * Baja sus cables de energía por el ducto hacia `P1`:
     * Pin **`5V`** de la ESP32-S3 CAM → **Riel ROJO 1 (`+5 V`)**.
     * Pin **`GND`** de la ESP32-S3 CAM → **Riel AZUL (`GND`)**.
     * **3 LEDs blancos:** cada LED con su propia resistencia de **`220 Ω`** desde el **Riel ROJO 1 (`+5 V`)**, y sus 3 patas negativas (`-`) juntas al pin **`D23`**. Prenden con `0` (`LUZ_ENCENDIDA_EN_BAJO = True` en `config.py`) y solo cuando hay billete, para no deslumbrar al sensor de la ranura. Su cable negativo va aparte, no unido al GND de los LED IR.
5. **Atornillar `P3` sobre `P2`:**
   * Pasa todos los cables de `P3` hacia abajo por el ducto trasero derecho, asienta `P3` sobre la bóveda `P2` y fíjalo con **4 tornillos M3 × 10 mm** desde adentro del techo de la bóveda `P2` (con la puerta abierta).

---

## PASO 4: Clasificador, Huella, Bocina, Riel y Tapa (`05_P4`, `06_P4b`, `07_P4c`)

1. **Atornillar `P4` sobre `P3`:**
   * Coloca `05_P4_clasificador.stl` sobre `P3` (pasando los cables del riel, huella y bocina por el ducto trasero derecho) y fíjalo con **4 tornillos M3 × 10 mm** desde adentro del piso de `P4`.
2. **Bocina (`SPK_1` y `SPK_2`):**
   * Coloca la bocina detrás de la rejilla hexagonal izquierda del chaflán, prénsala con la **barra (`barra_bocina`)** y **2 tornillos M3 × 10 mm**, y conéctale los 2 cables que suben desde `SPK_1` (Pin 6) y `SPK_2` (Pin 8) del DFPlayer.
3. **Lector de Huella AS608 (`D4` y `D5`):**
   * Atornilla por fuera el **bisel (`P4d_bisel_huella`, braille `"huella"`)** con **2 tornillos M3 × 10 mm** y mete el **AS608** en su cuna interior hasta que el prisma asome al ras del bisel.
   * Baja sus 4 cables por el ducto hacia `P1`:
     * **`V`** → **Riel ROJO 2 (`+3.3 V`)**.
     * **`GND`** → **Riel AZUL (`GND`)**.
     * **`TX` del AS608** → pin **`D4`** de la ESP32.
     * **`RX` del AS608** → pin **`D5`** de la ESP32.
     * *(Deja `VA`, `TCH`, `D+` y `D-` sin conectar).*
4. **Riel de Monedas con 4 Ventanas (`06_P4b_cartucho_riel_sensores.stl`, `D13, D14, D26, D34`):**
   * Hay 4 barreras, una en cada hueco entre ventanas, de izquierda (entrada) a derecha: **Barrera 0** justo antes de la ventana de $1 → **`D13`**; **Barrera 1** entre $1 y $2 → **`D14`**; **Barrera 2** entre $2 y $5 → **`D26`**; **Barrera 3** entre $5 y $10 → **`D34`**.
   * **Al frente (4 tubos de Ø 5.3):** mete los **4 LEDs IR negros de 5 mm** **hasta el tope** (la pestaña topa con el tubo y la punta queda escondida). Pega sus cables por fuera de la pared de enfrente (cinta o silicón) y llévalos hasta el final de la rampa. Pata negativa (`-`) a **Riel AZUL (`GND`)**; pata positiva (`+`) a su resistencia de **`100 Ω`** en el **Riel ROJO 2 (`+3.3 V`)**.
   * **Atrás (4 tubos de Ø 3.4):** mete cada **fototransistor transparente de 3 mm** por el agujero de la pared de atrás de su ducto de cable, hasta que su pestaña tope con el tubo. Dobla las patas hacia arriba dentro del ducto y saca el cable por la salida de atrás, en la parte alta. Pata del emisor a **`GND`**; la otra a su GPIO, con **`100 kΩ`** a **`+3.3 V`**.
   * Prueba con `firmware/pruebas/prueba3_monedas.py` antes de pegar: libre `0`, tapado `1`.
   * Asienta el riel `06_P4b_cartucho_riel_sensores.stl` sobre las repisas inclinadas de `P4`.
5. **Tapa Superior (`07_P4c_tapa.stl`):**
   * Una vez probado el riel, coloca la tapa `07_P4c_tapa.stl` y asegúrala por detrás con **2 tornillos M3 × 10 mm**.
