# ============================================
# Proyecto: K9-Locate & Care (K9 Rescue Cam)
# Archivo:   esquema.md
# Objetivo: Esquema de Cloud Firestore
# Equipo: Monserrat Lagos Guerrero (23240348), Ian Alberto Vargas Martínez (23240371)
# Materia: Sistemas Programables — ISC TecNM León 
# Semestre: ago-dic-2026
# ============================================

## 1. ¿Cómo está organizada la base de datos?

Nuestra base de datos en Firestore tiene dos colecciones principales que se actualizan con el prototipo (`estado_actual` y `eventos`), además de la colección `k9-locate-care` que usamos para las pruebas iniciales de sensores e IA.

```text
/(default) (Cloud Firestore)
├── estado_actual/
│   └── actual/
│       ├── actualizado_en: timestamp       (ej. 25 nov 2026, 9:27:03 p.m. UTC-6)
│       ├── ax: -1.05                       (number - MPU-6050 eje X)
│       ├── ay: 0.51                        (number - MPU-6050 eje Y)
│       ├── az: 2                           (number - MPU-6050 eje Z)
│       ├── bpm: 0                          (number - Pulso cardiaco)
│       ├── buzzer: 0                       (number - 0 apagado, 1 encendido)
│       ├── hum: 13                         (number - Humedad DHT11 %)
│       ├── ir: 606                         (number - Lectura IR del MAX30100)
│       ├── lat: 0                          (number - Latitud GPS)
│       ├── lon: 0                          (number - Longitud GPS)
│       ├── mascota: "Cookie"               (string - Nombre de la mascota)
│       ├── red: 278                        (number - Lectura RED del MAX30100)
│       ├── satellites: 0                   (number - Satélites conectados)
│       ├── spo2: 0                         (number - Oxigenación %)
│       └── temp: 27                        (number - Temperatura DHT11 °C)
│
├── eventos/
│   └── {eventoId}/                         (ID automático)
│       ├── detalle: "Control de silbato desde interfaz"  (string)
│       ├── fecha: timestamp                              (timestamp)
│       ├── mascota: "Cookie"                             (string)
│       └── tipo: "silbato_on"                            (string)
│
└── k9-locate-care/                         (Estructura de pruebas iniciales)
    └── {timestamp}/                        (ej. 1730553600)
        ├── sensor1_temperatura: 25.4       (number)
        ├── sensor2_pulso_bpm: 85           (number)
        ├── sensor3_actividad_g: 1.02       (number)
        ├── sensor4_gps: [21.1221° N, 101.6826° W]  (geopoint)
        └── eventos_ia/                     (Subcolección)
            └── {eventoIaId}/               (ID automático)
                ├── accion: "buzzer_ON"           (string)
                ├── confianza: 0.88               (number)
                └── deteccion: "rostro_persona"   (string)
```

---

## 2. ¿Qué guarda cada colección?

### `estado_actual/actual`
Aquí solo hay un documento (`actual`) que se va sobrescribiendo con los datos más recientes que mandan los sensores y el estado del buzzer. La página web lee este documento en tiempo real para mostrar cómo está la mascota en ese momento.

| Campo | Tipo | De dónde sale | Qué es | Ejemplo |
| :--- | :--- | :--- | :--- | :--- |
| `actualizado_en` | `timestamp` | Sistema | Fecha y hora del último dato recibido | `25 nov 2026 21:27:03 UTC-6` |
| `mascota` | `string` | Configuración | Nombre del perro | `"Cookie"` |
| `temp` | `number` | DHT11 | Temperatura ambiente en °C | `27` |
| `hum` | `number` | DHT11 | Porcentaje de humedad ambiente | `13` |
| `ax`, `ay`, `az` | `number` | MPU-6050 | Lectura del acelerómetro en los 3 ejes | `-1.05`, `0.51`, `2` |
| `bpm` | `number` | MAX30100 / MAX30102 | Latidos por minuto | `0` |
| `spo2` | `number` | MAX30100 / MAX30102 | Saturación de oxígeno (%) | `0` |
| `ir`, `red` | `number` | MAX30100 / MAX30102 | Valores crudos de los LEDs infrarrojo y rojo | `606`, `278` |
| `lat`, `lon` | `number` | GPS NEO-6M | Coordenadas de latitud y longitud | `0`, `0` |
| `satellites` | `number` | GPS NEO-6M | Cantidad de satélites que detectó el GPS | `0` |
| `buzzer` | `number` | Buzzer pasivo | Estado del silbato (`0` apagado, `1` encendido) | `0` |

### `eventos/{eventoId}`
Aquí se guarda el historial de cosas que van pasando (por ejemplo, cuando se activa el silbato desde la interfaz web o se dispara algún evento). Firebase genera el ID de cada documento de forma automática y todos manejan estos cuatro campos:

| Campo | Tipo | Qué guarda | Ejemplo |
| :--- | :--- | :--- | :--- |
| `tipo` | `string` | Nombre corto del evento | `"silbato_on"` |
| `detalle` | `string` | Breve explicación de qué pasó o de dónde vino | `"Control de silbato desde interfaz"` |
| `fecha` | `timestamp` | Fecha y hora en que ocurrió el evento | `24 nov 2026 20:07:49 UTC-6` |
| `mascota` | `string` | Nombre de la mascota | `"Cookie"` |

### `k9-locate-care/{timestamp}` y subcolección `eventos_ia`
Esta colección la creamos al principio del proyecto para probar el guardado de lecturas de sensores junto con las detecciones faciales del modelo OpenCV (SSD Caffe).

| Parte | Campo | Tipo | Qué guarda | Ejemplo |
| :--- | :--- | :--- | :--- | :--- |
| Documento `{timestamp}` | `sensor1_temperatura` | `number` | Temperatura en °C | `25.4` |
| Documento `{timestamp}` | `sensor2_pulso_bpm` | `number` | Ritmo cardíaco (BPM) | `85` |
| Documento `{timestamp}` | `sensor3_actividad_g` | `number` | Nivel de movimiento (g) | `1.02` |
| Documento `{timestamp}` | `sensor4_gps` | `geopoint` | Ubicación GPS | `[21.1221° N, 101.6826° W]` |
| Subcolección `eventos_ia` | `deteccion` | `string` | Qué detectó la cámara | `"rostro_persona"` |
| Subcolección `eventos_ia` | `accion` | `string` | Acción que se mandó al actuador | `"buzzer_ON"` |
| Subcolección `eventos_ia` | `confianza` | `number` | Seguridad de la detección (0 a 1) | `0.88` |

---

## 3. Reglas de Seguridad en Cloud Firestore (`firestore.rules`)

Las reglas publicadas en Cloud Firestore se encuentran en [`firestore.rules`](firestore.rules) y restringen la lectura y escritura de `estado_actual` (donde se guarda la ubicación GPS) y el registro en `eventos` exclusivamente a la cuenta del dueño mediante su identificador único (`request.auth.uid`), bloqueando el acceso a cualquier otro usuario o cuenta no autorizada:

```javascript
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /estado_actual/{docId} {
      allow read, write: if request.auth != null && request.auth.uid == "TU_UID_DEL_DUENO";
    }

    match /eventos/{eventoId} {
      allow read, create: if request.auth != null && request.auth.uid == "TU_UID_DEL_DUENO";
      allow update, delete: if false;
    }

    match /{document=**} {
      allow read, write: if false;
    }
  }
}
```

  ![Reglas publicadas en Cloud Firestore](Vista_Firestore_Reglas.png)