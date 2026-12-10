# SafeDrop IA — Arquitectura y resultados

Equipo 09 · Sistemas Programables · Instituto Tecnológico de León · 3 de diciembre de 2026.

## Alcance y versión
El proyecto final conserva el firmware y la lógica de recepción previamente comprobados. Los resultados corresponden a las pruebas del equipo del 3 de diciembre de 2026; la reorganización posterior no constituye una nueva validación física.

## Arquitectura vigente

```mermaid
flowchart LR
  E[ESP32 control] <-->|MQTT: sensores, reto y orden autenticada| M[Mosquitto]
  C[ESP32-S3 V3.7 / OV3660] <-->|MQTT: solicitudes y estado| M
  C -->|HTTP BMP| P[Python: capturas QR y YOLO]
  P <-->|MQTT| M
  P <-->|Validar y consumir| Q[(SQLite: pases integrados)]
  M --> F[Monitor Firebase]
  P --> L[Sesiones y evidencias locales]
  L --> S[Sincronizador de evidencias]
  F --> D[(Cloud Firestore)]
  S --> D
  D --> U[Dashboard SafeDrop]
  U -->|Generar pase| Q
  P -->|Vista previa en RAM| U
  P --> R[Respaldo privado de QR autorizado]
```

## Secuencia de entrega
El PIR inicia la visita y la cámara toma hasta cinco fotografías. Python detecta personas mediante YOLO11n y busca QR con lectura original, ampliación y mejora de contraste. Un pase nuevo, vigente y de un uso se consume; la orden de apertura utiliza HMAC-SHA256 y reto fresco. El controlador exige referencia de peso estable, activa el SG90 con 1600 µs durante 700 ms y desactiva PWM. El HX711 detecta depósito con incremento mínimo de 20 g y dos lecturas estables. Se cierra manualmente la puerta y se espera diez segundos con peso estable; después se ordena bloqueo con 1400 µs durante 700 ms. Si falta el peso válido o se retira el paquete, el código cancela el cierre automático. El sistema no mide posición de puerta o seguro.

## Resultados
| Comprobación | Resultado | Evidencia |
|---|---|---|
| Pruebas automatizadas | 66/66, 2.863 s, salida 0 | Captura de consola entregada por el equipo |
| Recepción completa | 10 ciclos consecutivos exitosos | Reporte del equipo |
| QR válido, reutilizado y caducado | Apertura / rechazo / rechazo | Reporte del equipo |
| SG90, retención sin PWM y cierre | Funcionamiento comprobado | Reporte del equipo y montaje fotografiado |
| Firebase, galería y respaldo local | Comprobados | Reporte y capturas |
| Arranque sin Thonny | Comprobado | Reporte del equipo |
| Cancelación al retirar el paquete | Pruebas automatizadas aprobadas | Funcionamiento físico confirmado por el equipo el 8 de diciembre de 2026 |
| V4.4 rendimiento | 4.86–5.88 s por captura, media 5.37 s | Nueve mediciones de consola, sin pausa entre solicitudes |

La captura Inicio muestra 10 visitas, 50 imágenes, 0 visitas autorizadas y 9 depósitos en ventanas recientes diferentes; estos contadores no son totales históricos ni contradicen por sí solos las pruebas de autorización reportadas. La captura de Firestore muestra evidencia de almacenamiento JPEG en la colección existente de ensayo, no demuestra por sí sola un depósito V5. Las puntuaciones YOLO son confianza de inferencia, no exactitud estadística.

## Guía de entrega
El código final y las instrucciones están organizados por función; las revisiones anteriores permanecen en Git. Usar [manual de instalación](manual_instalacion.md), [esquema de control](../hardware/diagrama_electrico.md) y [reporte](reporte_final.md). El presupuesto de referencia se conserva en $1,183 MXN. Las imágenes de documentación están incorporadas en media/evidencias_finales, con datos privados ocultos. Video demostrativo E8: https://youtu.be/F2PtX9Z8NW0 (enlace proporcionado por el equipo).

## Conclusión
El equipo integró sensores, actuadores, dos microcontroladores, visión artificial, autorización temporal, comunicación MQTT y almacenamiento documental en un prototipo académico de recepción de paquetes. La solución final superó los problemas de captura, conectividad, control del servo y organización de registros mediante pruebas incrementales. Se alcanzó el objetivo funcional reportado sin introducir más componentes ni modificar el software validado durante el cierre documental.
