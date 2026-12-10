# Reconocimiento de billetes con IA

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `LEEME.md`  
> **Objetivo:** Cómo tomar las fotos, entrenar y probar la red que reconoce billetes.  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

Combina una red **ya entrenada** (BankNote-Net de Microsoft, que incluye pesos mexicanos; está en `modelo/`) con **fotos de tu propia cámara**. Corre en la compu, sin internet y sin instalar nada además de `requirements.txt`. Mientras no la entrenes, **todos los billetes se devuelven**.

Técnicas: transferencia de aprendizaje, descriptor propio que no depende del brillo, zona útil automática (descarta la llanta y la plataforma), aumento de datos, hasta 3 fotos por billete mientras avanza, y rechazo de lo desconocido.

## 1. Cámara y luz (antes de tomar fotos)
1. **Inclina la cámara** hacia el centro del billete (unos 30°) y un poco hacia atrás, alejándola de la llanta, con una cuña de cinta de espuma. No importa si la llanta tapa una parte: se descarta sola. Debe verse **al menos un tercio** del billete.
2. **3 LED blancos** detrás de la llanta, difuminados con papel blanco o cinta mate, controlados por el GPIO 23 de la ESP32 **principal**:
   - Cada LED: 5 V → 220 Ω → pata larga; las patas cortas juntas → GPIO 23 (prenden con 0, `LUZ_ENCENDIDA_EN_BAJO = True`).
   - Se prenden solos cuando entra un billete y se apagan al terminar el motor. Para las fotos de vacío y papel, `calibrar.py` los prende con el tema `omnidock/actuador/luz/cmd` (`ON`/`OFF`; si se queda en `ON`, se apagan solos a los 5 min).
3. **Enfoque:** si en `/ver` se ve muy borroso, gira con cuidado el lente, si tu módulo lo permite.
4. **Posición:** mete un billete y mira `/ver`. Si no llega a la cámara, sube `TIEMPO_ARRASTRE_FOTO` de 0.05 en 0.05 (en `config.py`). `TIEMPO_PASO_FOTO` es lo que avanza entre fotos: debe moverse 1 a 2 cm. Con los 3 avances el extremo de afuera **no debe soltarse de la llanta**.

Después de entrenar **no muevas** cámara, LED ni enfoque. Si cambian, repite las fotos (con letras nuevas, p. ej. M, N, O) y vuelve a entrenar: así pasó al reacomodar la caja, y la prueba en vivo dejó de reconocer los billetes hasta repetirlas.

## 2. Tomar fotos
Con Mosquitto y las dos placas prendidas y **`mqtt_bridge.py` apagado**, desde `servidor/`:

```powershell
$env:OMNIDOCK_IP_CAM = "192.168.137.XX"
```
Para saber la IP de la cámara: `powershell -ExecutionPolicy Bypass -File .\iniciar.ps1 -SoloBuscar`.

Primero vacío, para que aprenda qué es llanta y plataforma:

```powershell
python ia/calibrar.py capturar nada vacio 4
```

Luego cada billete. Se mete de las 4 formas posibles y en cada una toma 3 fotos:

```powershell
python ia/calibrar.py capturar 50 A
```

Repite con **3 billetes distintos** (A, B, C) de $20, $50, $100, $200 y $500; mezcla nuevos, gastados y las versiones que circulen. Son 60 veces en total (5 valores × 3 billetes × 4 formas). Al final, lo que se debe rechazar (papel blanco y de color, recibos, un billete de $1000):

```powershell
python ia/calibrar.py capturar nada papel 20
```

## 3. Entrenar
Opcional: pon las imágenes oficiales de Banxico en `ia/referencias/` (`20_Anv.png`, `20_Rev.png` … `500_Rev.png`, de las fichas de cada billete en banxico.org.mx). Con ellas se agregan 300 fotos sintéticas que imitan tu cámara (`ia/sinteticas.py`). No se suben al repositorio.
```powershell
python ia/calibrar.py entrenar
```
Revisa antes las fotos: si en alguna no se ve el billete (solo la plataforma o las monedas), muévela a `fotos_calibracion/nada/` con el nombre `sinbillete_….png`.

Tarda unos 20 a 30 minutos. Compara cinco redes (solo tus fotos, solo la preentrenada, las dos juntas, la preentrenada con más peso al color y el conjunto de las cuatro votando) con **billetes que no vieron** y guarda la mejor. Lo importante es **0 EQUIVOCADOS**; un rechazo solo pide volver a meterlo.

## 4. Probar
```powershell
python ia/calibrar.py probar
```

Luego arranca `mqtt_bridge.py` como siempre. Para probar sin escribir en Firebase: `$env:OMNIDOCK_SIN_FIREBASE = "1"` antes de arrancarlo.

## Ajustes
- `PROB_MINIMA` en `red_billetes.py`: más alta = menos errores y más rechazos.
- `MAX_FOTOS_BILLETE` y `CONFIANZA_DIRECTA` en `mqtt_bridge.py`.
- `RESOLUCION_CAM = "QVGA"` en `config.py`: más detalle, si tu Wi-Fi lo aguanta. Cámbialo **antes** de tomar las fotos.
- Reconoce la denominación; no detecta falsificaciones.
