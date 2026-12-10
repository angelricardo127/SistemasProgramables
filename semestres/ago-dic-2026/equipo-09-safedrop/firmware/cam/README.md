# SafeDrop — ESP32-S3 OV3660 V3.7

Objetivo: proporcionar vista previa, capturas QR e IA independientes. Integrantes: Alan Medina Rivas (23240426), Victor Hugo Ojeda Cabrera (23240390), equipo 09.

1. Mantener MicroPython compatible con camera (Camera, PixelFormat, FrameSize).
2. Copiar config.example.py como config.py privado con Wi-Fi, IP del broker y MQTT_USER/MQTT_PASS.
3. Copiar `main.py` definitivo a la raíz de la placa para arranque automático. Abrir la IP impresa por la cámara.

Vista previa HTTP /vista.bmp a 96x72 RGB888 (20790 bytes), sin publicar autorización. Foto QR 320x240 RGB565 convertida a BMP 24 bits (230454 bytes), ruta /foto.bmp. FOTO o botón Tomar fotografía QR publica safedrop/camara/foto. IA:<identificador> guarda ultima_ia.bmp a 320x240 y publica safedrop/camara/ia con URL /ia/<identificador>.bmp. La foto IA no sobrescribe la foto QR ni consume pases. Se eliminó la tercera captura de apertura. Cada archivo conserva únicamente la última imagen de su tipo. La página permite pausar la vista previa antes de tomar QR. PING cada 20 s, reconexión MQTT y ahorro de energía Wi-Fi desactivado.

Prueba física de integración reportada aprobada. La vista previa no es video fluido; la transferencia HTTP presenta latencia variable y las pruebas no incluyen estabilidad prolongada. LAN de pruebas sin autenticación; no exponer a Internet. No guardar credenciales ni fotos privadas en Git.

## Optimización V3.7

Copia el RGB565 completo, libera el búfer de cámara, convierte a BMP en RAM y guarda en una sola escritura. Conserva resoluciones, rutas y MQTT. Diagnósticos separados de captura, copia, liberación, conversión, guardado y envío HTTP. En pruebas reportadas, captura/guardado de foto completa 3.4–3.6 s frente a 5.1 s en V3.6; envíos de vista previa 38–1118 ms en el registro V3.7. Persiste FB-SIZE durante procesamiento y algún timeout HTTP; no se certifica video fluido ni estabilidad prolongada. QR y YOLO probados en V3.7.
