# 🖨️ Piezas para imprimir — OmniDock

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `README.md`  
> **Objetivo:** Guía para imprimir y armar las 8 piezas de la carcasa.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

Cada archivo `.stl` es **una pieza separada y ya orientada** para la impresora: ábrelo en tu laminador (Cura, PrusaSlicer, Bambu Studio…) y lanza la impresión **sin soportes**. Todas caben en una cama de **210 × 210 mm**.

- **Material:** PLA negro en todas las piezas (un solo rollo de 1 kg).
- **Boquilla:** 0.4 mm.
- **Ancho de línea:** 0.45 mm.

![Módulos P2, P3 y P4 en su orientación de impresión](../../media/piezas_para_imprimir.png)

## Qué imprimir y cómo

| Archivo | Pieza | Medida en la cama (mm) | ~Gramos | Capa | Notas |
|---|---|---|---:|---|---|
| `01_P1_zocalo.stl` | Zócalo electrónico | 180 × 160 × 34 | 88 | 0.28 | Marco para **dos protoboards de 830 puntos juntas** y salida del jack en la pared izquierda. |
| `02_P2_boveda.stl` | Bóveda | 180 × 160 × 70 | 242 | 0.28 | Frente en U: no hay puentes. **Bisagra oculta en el marco**: nada sobresale del frente. |
| `03_P2b_puerta.stl` | Puerta | 144 × 14 × 51 | 31 | 0.2 | Se imprime **de pie**, como va instalada. Usa **brim de 8 mm**. |
| `04_P3_billetes.stl` | Módulo de billetes | 180 × 160 × 72 | 315 | 0.28 | Ventilador al 100 % en el puente de la ranura (74 mm). |
| `05_P4_clasificador.stl` | Clasificador y chaflán | 180 × 160 × 59 | 164 | 0.28 | El chaflán a 45° y la rejilla salen sin soporte. |
| `06_P4b_cartucho_riel_sensores.stl` | **Riel de monedas con 4 ventanas** (una por moneda), 4 barreras IR entre ellas (LED de 5 mm al frente, receptor de 3 mm atrás) y orejas para pegar | 175 × 27 × 33 | 31 | 0.2 | Apoyado en su base, sin soportes. Ventilador al 100 % en los techos de las ventanas. |
| `07_P4c_tapa.stl` | Tapa con embudo y braille | 175 × 115 × 6 | 69 | 0.2, y **0.12** en las últimas capas | Cara superior hacia arriba, para que el braille salga redondo. |
| `08_piezas_chicas_juntas.stl` | **Todas las piezas chicas en una cama**: bisel de la ranura, bisel de la huella, brazo de la cámara, abrazadera del motor, 2 pisadores del servo y barra de la bocina | 164 × 110 × 16 | 37 | 0.12 | Braille y flechas hacia arriba. |

**Total:** unos **960 g** de las piezas de la alcancía (01–08), si todo saliera 100 % sólido. Con estos ajustes el laminador te dará un poco menos, porque los postes y refuerzos llevan relleno. Calcula **un rollo de 1 kg completo**.

## Ajustes del laminador
- **Perímetros:** 4 o más. Las paredes están diseñadas en múltiplos de 0.45 mm, así que salen completas.
- **Relleno:** 10–15 % giroide. Casi todo es pared, así que el relleno casi no se usa.
- **Soportes:** ninguno.
- **Brim:** solo en la puerta (8 mm). En las piezas grandes es opcional (5 mm), si tu cama despega en las esquinas.
- **Puentes:** ventilador al 100 % y 25 mm/s. El más largo es la ranura de billetes, de 74 mm.

## Orden recomendado
1. **Primero las piezas de prueba:** `06_P4b_cartucho_riel_sensores` (~31 g) y `08_piezas_chicas_juntas` (~37 g). Revisa que:
   - el braille se lea;
   - el billete entre en la ranura;
   - cada moneda se lea con su valor.
2. **`05_P4` y `04_P3`.** Prueba el riel y el paso del billete antes de seguir.
3. **`02_P2`, `03_P2b`, `01_P1` y `07_P4c`.**

## Tornillería (todo es un solo tamaño)
- **30 tornillos M3 × 10 mm**, cabeza de botón ISO 7380, llave Allen de 2 mm. Compra un paquete de 50.
- **1 tornillo M3 × 50 mm** para la bisagra, cabeza cilíndrica Allen DIN 912 (llave de 2.5 mm). Es el único de otro largo.
- Se roscan **directo al plástico**:
  - Los agujeros de Ø 2.6 mm son para roscar.
  - Los de Ø 3.4 mm son de paso.
- Los insertos de latón son opcionales.

| Unión | Tornillos |
|---|---:|
| Zócalo ↔ bóveda (desde dentro de la bóveda) | 4 |
| Bóveda ↔ módulo de billetes (desde dentro de la bóveda) | 4 |
| Módulo de billetes ↔ clasificador (desde dentro de P4) | 4 |
| Tapa (atrás) | 2 |
| L298N | 4 |
| Abrazadera del motor | 2 |
| Pisadores del servo | 2 |
| Brazo de la cámara | 2 |
| Bisel de la huella (desde fuera) | 2 |
| Barra de la bocina | 2 |
| Bisel de la ranura (desde fuera) | 2 |
| **Total** | **30** |

## Bisagra de la puerta
- **Montaje:**
  1. Pon la puerta en su lugar.
  2. Mete el **M3 × 50** desde arriba por los tres nudillos.
  3. Rosca la punta en el nudillo de abajo.
- **Detalles:**
  - La cabeza queda hundida en el nudillo de arriba.
  - La puerta gira libre: su nudillo es de Ø 3.5 mm.
- **Oculta:** el eje está 4 mm detrás del frente, dentro del marco. Por fuera solo se ve la junta; nada sobresale.
- **Seguridad:** el piso del módulo de billetes (P3) tapa la cabeza del tornillo, así que **con la alcancía armada no se puede quitar desde fuera**. Por eso la puerta se monta **antes** de poner P3.
- **Apertura:** la puerta abre unos **80°** y ahí el marco la detiene. Un tope por dentro, del lado del seguro, evita que se empuje hacia adentro.

## Riel de monedas con 4 ventanas y sensores (`06_P4b_cartucho_riel_sensores.stl`)
Cada moneda rueda recargada en la placa y cae por **su** ventana al ducto de su valor. Las ventanas tienen los altos de V1 (22, 24.2, 26.7 y 29.5 mm) y miden de ancho 1.5 mm más que su alto (23.5, 25.7, 28.2 y 31 mm), con esquinas rectas. Entre ventana y ventana hay una barrera infrarroja, a 8 mm sobre el piso:

| Barrera | Dónde | GPIO |
|---|---|---|
| 0 | justo antes de la ventana de $1 (a 4.5 mm de su borde) | 13 |
| 1 | entre las ventanas de $1 y $2 | 14 |
| 2 | entre las ventanas de $2 y $5 | 26 |
| 3 | entre las ventanas de $5 y $10 | 33 |

- **Cómo se cuenta:** la moneda cruza barreras mientras rueda; la última que cruzó dice dónde cayó. Solo la 0 = $1; hasta la 1 = $2; hasta la 2 = $5; las 4 = $10. Si ya no llega a la siguiente barrera en 1.2 s (`ESPERA_MONEDA_MS`), es que cayó. Las monedas pueden venir seguidas o repetidas: cada cruce se le da a la moneda más adelantada que aún no pasaba por ahí.
- **Sensores:** LED IR de **5 mm** (cápsula negra) en los tubos del **frente** (Ø 5.3); fototransistor de **3 mm** (cápsula transparente) en los tubos de **atrás** (Ø 3.4). Los dos van **hasta el tope**: la pestaña de atrás del sensor topa con la punta del tubo y la punta queda escondida dentro del agujero (el LED, unos 0.5 mm antes del canal; el receptor, unos 2.5 mm detrás de la cara de la placa). Holgura de 0.3 mm en el LED y 0.4 mm en el receptor. Si alguno entra muy apretado, pasa una broca de 5.5 o 3.5 mm a mano. Una gota de silicón por fuera.
- **Cables de los receptores:** detrás de cada tubo trasero hay un **ducto vertical cerrado** (interior de 4.4 × 2 mm), abierto por arriba y con una salida hacia atrás en la parte alta. El receptor se mete por el agujero de la pared de atrás del ducto (Ø 4.3: pasa su pestaña) hasta que la pestaña tope con el tubo; sus patas se doblan hacia arriba dentro del ducto y el cable sale por la salida de atrás. Los ductos quedan en los huecos entre ventanas, fuera del paso de las monedas (el más cercano, a 0.24 mm del borde de la ventana de $10, detrás de la placa), sobre las paredes divisorias de P4: no tocan a las monedas que caen. Sobre la barrera 0 la tapa queda a 1.7 mm: ahí saca el cable **por la salida de atrás**, no por encima. Usa cable delgado (de 26 a 28 AWG o una tira de cable plano). Los cables de los **LED del frente** quedan fuera del canal de las monedas: júntalos por fuera de la pared de enfrente con cinta o una gota de silicón y llévalos hasta el final de la rampa, rumbo al ducto de cables.
- **Circuito por barrera (probado en hardware):** LED con **100 Ω** a 3.3 V y cátodo a GND; fototransistor con **100 kΩ** del GPIO a 3.3 V y emisor a GND (sin `PULL_UP` interno), sin capacitor. Libre = `~0.02 V` (`0`), cortado = `~2.81 V` (`1`).
- **Colocar y pegar:** las patas apoyan en las repisas de P4 y dos **orejas** quedan a 0.4 mm de las paredes izquierda y derecha: el riel entra centrado y no se recorre. Pega en las repisas, bajo las patas, y entre las orejas y las paredes. La oreja izquierda es baja (4 mm) porque justo encima cae la moneda. Si no entra, lija la cara de afuera de las orejas.
- **Impresión:** apoyado en su base, sin soportes. El techo de cada ventana es un puente de 22–30 mm: ventilador al 100 % y 25 mm/s.
- **Prueba antes de pegar:** dentro de P4, sin pegamento, con `firmware/pruebas/prueba3_monedas.py`: 20 monedas de cada valor y luego varias seguidas.
- **Barrera de la ranura de billetes (P3, GPIO 32 / ADC1):** 5.º par, con el receptor transparente desde abajo en el orificio de Ø 8 mm de la plataforma (`x = -25, z = 66`) y el LED negro arriba en el poste frontal (`x = -25, y = 30`). LED con **1 kΩ** y fototransistor con **10 kΩ**, para que el IR no atraviese el billete.

## Cableado
- Todos los cables suben por el **ducto cerrado de la esquina trasera derecha**, desde la base hasta P4.
- El ducto tiene **una salida en cada módulo**:
  - en la bóveda (P2), alta, para el servo y el reed;
  - en P3, para el motor, el L298N, los sensores y la cámara;
  - en P4, para el lector y la bocina.
- La salida de la bóveda está arriba para que las monedas que rebotan no caigan dentro del ducto.

## Otras cosas
- **Lector de huella:** se baja dentro de su cuna con la tapa quitada, hasta que el prisma quede al ras del chaflán. El bisel (ventana de 18 × 23 mm, más chica que el prisma) lo detiene por fuera.
- **MC-38:**
  - El reed va a presión en el bolsillo del piso de la bóveda, detrás del umbral. Así queda escondido y protegido.
  - El imán entra por el lado izquierdo del bolsillo de abajo de la puerta (con una gota de pegamento).
  - Con la puerta cerrada quedan a ~7 mm; el MC-38 los detecta hasta unos 15 mm.
- **Protoboards:**
  - Van **dos de 830 puntos juntas** (165 × 110 mm), a lo ancho, dentro del marco bajo del zócalo, pegadas con su propia cinta.
  - La clema del cargador (con su capacitor de 1000 µF) va en el extremo izquierdo de la protoboard de atrás; el cable del cargador entra por la ranura de la pared izquierda.
  - Hay ~20 mm de alto libre sobre las protoboards: usa cables cortos y planos, no puentes en arco.
  - La parte de atrás del zócalo queda abierta para llegar al USB del ESP32 y a la microSD.
