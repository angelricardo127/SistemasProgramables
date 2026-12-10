# Esquema de Firebase Realtime Database — CineSphere

Proyecto CineSphere · Equipo 01 · Sistemas Programables (ISC TecNM León) · ago-dic-2026

La base de datos la escriben dos programas de la PC con la **misma llave de cuenta de servicio**:

| Quién escribe | Qué sube |
|---|---|
| Interfaz JavaFX (`interfaz/.../service/CloudStore.java`, `FirebaseClient.java`) | presets de la línea de tiempo, historial de la IA automática, eventos y estado de los actuadores |
| Servidor Python (`servidor/mqtt_bridge.py`, llamado por `servidor/ia/deteccion_efectos.py`) | detecciones de la IA y su estado actual |

El ESP32 **no** se conecta a Firebase: sigue hablando por Bluetooth con la interfaz, y la interfaz registra lo que le manda.
Todo lo de la interfaz se guarda también en la PC (`%USERPROFILE%\.cinesphere\`), así funciona sin internet.
Las fechas `t` son milisegundos desde 1970 (UTC) y `fecha` es la hora local legible.

```
/
├── presets/
│   └── <id>                        un preset de la línea de tiempo
├── historial_ia/
│   └── <sesión>/                   una sesión = cada vez que se abre la interfaz (2026-11-28_21-05-33)
│       └── <clave automática>      lo que detectó la IA y lo que activó
├── ia/
│   └── detecciones/
│       └── <clave automática>      cada cambio de escena que ve la cámara
├── eventos/
│   └── <día>/                      2026-11-28
│       └── <clave automática>      secuencia enviada, prueba, IA, pausa, detener...
├── estado_actual/
│   ├── ia                          última lectura de la IA (cada 2 s como máximo)
│   └── actuadores/
│       ├── humidificador_1 … humidificador_4
│       ├── ventiladores
│       ├── motor
│       └── servo
└── prueba/conexion                 lo escribe "mqtt_bridge.py --probar"
```

## presets/&lt;id&gt;

- Preset **de un video**: `id = "video_" + clave del video`. La clave es el nombre del archivo (solo letras, números,
  `_` y `-`) más su tamaño en bytes, p. ej. `video_trailer_mp4_10485760`. Al abrir ese video en la interfaz, su preset
  se carga solo.
- Preset **sin video**: `id = "p_" + nombre`, p. ej. `p_demo_humo`. Se elige de la lista de la ventana *Presets*.

```json
{
  "id": "video_trailer_mp4_10485760",
  "nombre": "Tráiler",
  "duracion": 60.0,
  "actualizado": 1764380000000,
  "video": { "clave": "trailer_mp4_10485760", "nombre": "trailer.mp4" },
  "bloques": [
    { "tipo": "FAN_LEFT_TO_RIGHT", "inicio": 1.0, "duracion": 2.0, "valor": 75 },
    { "tipo": "SERVO_ROTATE",      "inicio": 2.0, "duracion": 2.0, "valor": 120 },
    { "tipo": "DIFFUSER_1",        "inicio": 0.5, "duracion": 2.0 },
    { "tipo": "AI_AUTO",           "inicio": 10,  "duracion": 30 }
  ]
}
```

`tipo` es el nombre de `EffectType` en Java: `FAN_LEFT_TO_RIGHT`, `FAN_RIGHT_TO_LEFT`, `SERVO_ROTATE`, `DIFFUSER_1` … `DIFFUSER_4`
y `AI_AUTO`. `valor` solo existe en ventiladores (potencia %) y servo (ángulo °). Si `video` no existe, es un preset sin video.
Si el mismo preset está en la PC y en la nube, gana el de `actualizado` más reciente.

## historial_ia/&lt;sesión&gt;/&lt;clave&gt;

Se guarda cuando la IA automática (bloque *IA automática* de la línea de tiempo) cambia de escena, activa algo o avisa algo.

```json
{
  "t": 1764380000000, "fecha": "2026-11-28 21:06:10", "sesion": "2026-11-28_21-05-33",
  "video": "trailer.mp4", "tiempo_video_s": 42.5,
  "escena": "humo_viento", "nombre": "Humo / viento", "confianza": 0.71,
  "probabilidades": { "citrico": 0.05, "mar": 0.12, "humo_viento": 0.71 },
  "origen_video": "USB",
  "activado": "humidificador_3 + humidificador_4 + ventiladores + motor",
  "ordenes": ["{\"device\":\"DIFFUSER\",\"id\":3,\"start\":0,\"end\":5.0}", "..."],
  "mensaje": "IA: humo/viento → difusores 3 y 4 + ventiladores y motor"
}
```

`activado` es `"nada"` si solo cambió la escena o si un olor tuvo que esperar (el aviso queda en `mensaje`).

## ia/detecciones/&lt;clave&gt;  (servidor Python)

```json
{ "t": 1764380000000, "fecha": "2026-11-28 21:06:10",
  "escena": "mar", "nombre": "Mar", "confianza": 0.66,
  "probabilidades": { "citrico": 0.04, "mar": 0.66, "humo_viento": 0.08, "otro": 0.22 },
  "origen_video": "USB" }
```

`escena` es `"nada"` cuando deja de detectarse algo.

## eventos/&lt;día&gt;/&lt;clave&gt;  (interfaz)

```json
{ "t": 1764380000000, "fecha": "2026-11-28 21:06:10", "sesion": "2026-11-28_21-05-33",
  "tipo": "prueba", "medio": "BLUETOOTH",
  "actuadores": "humidificador_1",
  "orden": "{\"device\":\"DIFFUSER\",\"id\":1,\"start\":0,\"end\":2.0}" }
```

`tipo`: `secuencia_enviada` (con `bloques`), `reproducir` (con `desde_s`), `pausa`, `detener`, `prueba` (botón Probar) o `ia`
(orden de la IA automática).

## estado_actual/actuadores/&lt;dispositivo&gt;  (interfaz)

Se actualiza con cada prueba, orden de la IA o *Detener* (todo en `activo: false`).

```json
{ "activo": true, "desde": 1764380000000, "hasta": 1764380005000, "origen": "ia", "valor": 100, "unidad": "%" }
```

`motor` además trae `direccion` (`izq_a_der` o `der_a_izq`): el bloque de ventilador también gira el motor paso a paso.
`hasta` indica cuándo se apaga solo. Las secuencias completas (botón Enviar / reproducir) no cambian este estado,
porque las ejecuta el ESP32 por su cuenta; quedan en `eventos`.

## estado_actual/ia  (servidor Python)

Lo mismo que devuelve `http://localhost:8080/estado` (escena, nombre, confianza, prob, origen, fps) más `t` y `fecha`.

## Reglas

`firebase/reglas.json`: nadie puede leer ni escribir desde internet sin llave (`.read/.write: false`). La interfaz y el
servidor usan la cuenta de servicio, que tiene acceso completo. Las reglas también agregan índices por fecha (`t`).
