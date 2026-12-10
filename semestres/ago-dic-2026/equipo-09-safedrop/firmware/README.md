# Firmware SafeDrop IA

- [main.py](main.py): programa definitivo de la ESP32 de control.
- [seguro.py](seguro.py): módulo del protocolo autenticado; copiar sin cambiar su nombre.
- [hal/hx711.py](hal/hx711.py): driver de peso.
- [hal/config.example.py](hal/config.example.py): plantilla privada, copiar como config.py y completar la clave compartida.
- [cam/main.py](cam/main.py): firmware de la cámara ESP32-S3. No requiere actualización.
- [hal/pruebas/](hal/pruebas/): pruebas individuales; ejecutar con el programa integrado detenido.

El firmware definitivo es idéntico al previamente validado por el equipo. Si ya está instalado, no es necesario volver a cargarlo. GPIO23, PWM 50 Hz, 1600 µs apertura y 1400 µs cierre, 700 ms y PWM a cero; fuente 5 V independiente y tierra común. Ver [manual de instalación](../docs/manual_instalacion.md) y [tabla HAL](../hardware/tabla_hal.md).
