# Servidor SafeDrop IA

## Inicio
Desde esta carpeta abrir **INICIAR_SAFEDROP.cmd**. Opción 1 para recepción automática supervisada; 2 para pruebas automatizadas; 3 para consultar respaldo QR. Ver [manual de instalación](../docs/manual_instalacion.md).

## Dependencias en Windows
Usar Python compatible con las dependencias (el equipo utilizó Python 3.12 y 3.14 según la PC). Mantener el entorno existente si ya funciona. Crear el entorno solo para una instalación nueva:

```powershell
py -3.12 -m venv .venv_ia
.\.venv_ia\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\.venv_ia\Scripts\python.exe -m pip install -r requirements.txt
.\.venv_ia\Scripts\python.exe -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"
```

Instalar Mosquitto y disponer de sus permisos locales. Guardar firebase_key.json en %USERPROFILE%\SafeDrop_privado; no publicarlo. Generar la clave del servo una sola vez con preparar_clave.py y configurar las placas conforme al manual. No reemplazar claves existentes ni borrar las bases locales.

## Módulos
- iniciar_safedrop.ps1: coordinación de los cuatro procesos.
- mqtt_bridge.py y ia/captura_visitas.py: MQTT, capturas, YOLO y autorización QR.
- monitor_firebase.py: telemetría, estados y entregas.
- evidencias_firebase.py: sincronización de visitas y fotografías.
- control_servo.py, autorizacion_qr.py, qr_validacion.py, qr_ensayo.py y qr_autorizacion_http.py: autorización, seguridad y persistencia compatible.
- historial.py, vista_qr.py, rendimiento.py y actividad.py: módulos auxiliares de historial, encuadre, rendimiento y panel.
- [pruebas/](pruebas/README.md): pruebas automatizadas por funcionalidad (66 de la batería principal y tres adicionales de la base QR).

No iniciar procesos por separado además del lanzador. Los módulos tienen nombres definitivos; los identificadores técnicos del protocolo y las rutas de datos privados se conservan para no romper la integración. Los programas experimentales anteriores quedan en el historial de Git.

## Validación técnica sin apertura
Con el servo desalimentado y consentimiento de captura, desde servidor/ ejecutar `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\iniciar_safedrop.ps1` (opcionalmente `-Rapido`). No ejecutar junto con el modo integrado. Las bases de ensayo permanecen independientes.
