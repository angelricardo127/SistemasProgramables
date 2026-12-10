# SafeDrop — HAL de control

Copiar [main.py](../main.py), [seguro.py](../seguro.py) y [hx711.py](hx711.py) a la raíz de la ESP32 normal; mantener config.py privado y umqtt. Consultar [manual](../../docs/manual_instalacion.md) y [tabla HAL](../../hardware/tabla_hal.md).

PIR GPIO27; LDR GPIO34; HC-SR04 TRIG GPIO18 / ECHO GPIO19 con divisor de voltaje; relé activo bajo GPIO26; buzzer GPIO25; SG90 GPIO23; HX711 DT GPIO32 / SCK GPIO33. SG90 50 Hz: 1600 µs apertura y 1400 µs cierre, 700 ms y PWM a cero. Fuente de 5 V independiente y tierra común. Plataforma vacía durante la tara. Solo órdenes autenticadas para el seguro.

[Pruebas individuales](pruebas/): ejecutar por separado, con el programa integrado detenido. No usar pulsos antiguos de servo en el montaje final.
