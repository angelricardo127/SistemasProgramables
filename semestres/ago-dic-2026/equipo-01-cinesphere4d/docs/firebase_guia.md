# Guía: conectar CineSphere con Firebase (paso a paso)

Proyecto CineSphere · Equipo 01 · Sistemas Programables (ISC TecNM León) · ago-dic-2026

Mientras no hagas esto, **todo funciona igual** y se guarda solo en la PC (`%USERPROFILE%\.cinesphere\`).
Cuando termines, la interfaz y el servidor de la IA suben solos a la nube. El plan gratuito (Spark) alcanza.

## 1. Crear el proyecto

1. Entra a <https://console.firebase.google.com> con tu cuenta de Google.
2. **Crear un proyecto** (o "Agregar proyecto"). Nombre: `cinesphere` (Firebase le agrega letras al final, está bien).
3. Google Analytics: **desactívalo** (no hace falta). Clic en **Crear proyecto** y espera a que termine.

## 2. Crear la base de datos (Realtime Database)

1. En el menú de la izquierda: **Compilación → Realtime Database** (a veces dice *Build* o está en *Bases de datos y almacenamiento*).
2. **Crear base de datos**. Ubicación: **Estados Unidos (us-central1)**.
3. Reglas de seguridad: elige **Comenzar en modo bloqueado** y **Habilitar**.
4. Arriba de los datos aparece la dirección de la base, algo como
   `https://cinesphere-ab12c-default-rtdb.firebaseio.com/`. **Cópiala**: es la *URL de la base de datos*.

## 3. Poner las reglas del proyecto

1. En Realtime Database, pestaña **Reglas**.
2. Borra lo que hay, pega todo el contenido de `firebase/reglas.json` y da **Publicar**.
   (Así nadie puede leer ni escribir desde internet; solo nuestros programas con la llave.)

## 4. Descargar la llave de servicio

1. Engrane ⚙ junto a "Descripción general del proyecto" → **Configuración del proyecto** → pestaña **Cuentas de servicio**.
2. Con *Firebase Admin SDK* seleccionado, clic en **Generar nueva clave privada** → **Generar clave**.
3. Se descarga un archivo `.json` (algo como `cinesphere-ab12c-firebase-adminsdk-xxxx.json`).
4. Muévelo a la carpeta `firebase/` del repositorio y **renómbralo** a `llave_servicio.json`.

> ⚠ Esa llave da acceso total a la base. **No la subas a GitHub, no la mandes por chat ni la pongas en el reporte.**
> El repositorio ya la ignora (`.gitignore`), pero revisa antes de cada commit que no aparezca en `git status`.
> Si se filtra: en la misma pantalla de Cuentas de servicio → *Administrar permisos* → borra esa clave y genera otra.

## 5. Configuración local

1. En `firebase/`, copia `config_ejemplo.json` y nombra la copia `config_local.json`.
2. Ábrela y pega tu URL del paso 2:

```json
{
  "databaseURL": "https://cinesphere-ab12c-default-rtdb.firebaseio.com",
  "llave": "llave_servicio.json"
}
```

Al final la carpeta queda así (los tres primeros se suben a GitHub; los dos últimos, no):

```
firebase/
├── reglas.json
├── esquema.md
├── config_ejemplo.json
├── config_local.json      ← tuyo, no se sube
└── llave_servicio.json    ← tuyo, no se sube
```

## 6. Probar

En PowerShell, desde la carpeta `servidor`:

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
& $env:LOCALAPPDATA\CineSphere\venv\Scripts\python.exe mqtt_bridge.py --probar
```

Debe decir `Firebase activo: https://...` y `Escrito y leído de Firebase: {...}`. En la consola de Firebase aparece
`prueba/conexion`.

Luego abre la interfaz → **Guardar**: abajo de "Guardar la línea de tiempo" debe decir `Firebase: cinesphere-...`.
Guarda un preset y aparece en `presets/` en la consola.

## Si algo falla

| Mensaje | Qué hacer |
|---|---|
| `falta firebase/config_local.json` | Paso 5. El nombre debe ser exacto. |
| `falta la llave llave_servicio.json` | Paso 4: renombra el archivo descargado. |
| `Google rechazó la llave (400/401)` | La llave se borró o el reloj de la PC está mal. Genera otra. |
| `Firebase respondió 401/404` | Revisa la URL de `databaseURL` (sin `/` final, debe ser la de *Realtime Database*). |
| `No module named firebase_admin` | Instala con el primer comando del paso 6. |

Qué se guarda y dónde: `firebase/esquema.md`.
