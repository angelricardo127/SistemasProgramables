# SafeDrop IA — Manual de usuario

## Iniciar y operar
Abrir `servidor/INICIAR_SAFEDROP.cmd`, elegir 1 para recepción automática supervisada, introducir IP de cámara y confirmar las condiciones indicadas. Usar red privada y supervisión presencial. Plataforma vacía durante la tara. La opción 2 ejecuta la batería automatizada; la opción 3 abre el respaldo privado de autorizaciones. La validación sin apertura queda como alternativa técnica en la guía del servidor.

Panel local: http://127.0.0.1:8083/.

| Apartado | Uso |
|---|---|
| Inicio | Indicadores recientes, sensores, cámara, estado ordenado del seguro e historial de peso |
| Visitas y evidencias | Últimas diez visitas y fotografías disponibles, descarga JPG |
| Actividad | Filtros de fecha, tipo y resultado; exportación CSV |
| Pases QR | Generar y guardar un pase temporal de un solo uso |
| Cámara QR | Vista previa local para encuadrar el pase; no requiere pulsar captura |
| Diagnóstico | Lecturas, reporte de relé y prueba supervisada de buzzer |

## Recepción
Generar un pase nuevo; mostrarlo completo ante la cámara cuando el PIR inicie una visita. El reconocimiento consume el pase y solicita una apertura autenticada. Abrir manualmente la puerta desbloqueada, depositar el paquete, cerrar la puerta y retirar las manos. El seguro se acciona al confirmar peso estable y completar la espera de diez segundos. Verificar físicamente el bloqueo y el registro. Si falta peso estable, se cancela el bloqueo automático; comprobar el mecanismo antes de reintentar.

## Consultas y cierre
El panel se actualiza automáticamente; sus indicadores se limitan a registros recientes. La fotografía de autorización se conserva en la PC, fuera de Git. La galería consulta imágenes de Firestore. No compartir pases, credenciales o fotografías personales.

Cerrar los cuatro procesos con Ctrl+C y cerrar sus ventanas. Mosquitto puede permanecer activo. [Instalación](manual_instalacion.md).
