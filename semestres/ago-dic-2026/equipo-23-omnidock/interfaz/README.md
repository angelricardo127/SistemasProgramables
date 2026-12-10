# Interfaz Web (Dashboard IoT) — OmniDock

> **Proyecto:** OmniDock — Alcancía Inteligente  
> **Archivo:** `README.md`  
> **Objetivo:** Documentación del dashboard web (MQTT por WebSockets, Chart.js y Firebase).  
> **Equipo:** Israel Domínguez Zendejas (23240380), Jesús Fernández Olmos (23240357), Emilio Uriel Rocha Manzano (23240356)  
> **Materia:** Sistemas Programables — ISC TecNM León · **Semestre:** ago-dic-2026

Panel de control web de alto contraste diseñado bajo la rúbrica del **Sprint 3 y 4**, permitiendo el monitoreo y control total de la alcancía inteligente OmniDock en tiempo real sin recargar la página.

## Características Implementadas (Sprint 3)
* **Conexión MQTT sobre WebSockets:** Comunicación bidireccional directa con el broker Mosquitto local en el puerto `8884`.
* **Gráfica Histórica (Chart.js):** muestra el saldo al final de cada periodo (línea) y lo que entró en ese periodo (barras). Por defecto agrupa por **día** (últimos 30 días) y con los botones **Hora / Día / Semana / Mes** cambia a las últimas 24 horas, 12 semanas o 12 meses. Los datos llegan del servidor por el tópico retenido `omnidock/servidor/historico`, así que al abrir la página ya aparece todo el historial.
* **Sistema de Alertas Visuales:** Detección de intrusiones mediante el sensor magnético (MC-38) y notificaciones en rojo intenso en la bitácora si se rechaza una huella en el AS608 o se inserta un objeto inválido.
* **Integración Firebase:** Indicador en vivo (`Badge`) que verifica si el servidor Python backend mantiene comunicación exitosa con el esquema de Firebase en la nube.
* **Control de Actuadores:** Botones de liberación manual del servomotor MG90S (Cerrojo) e interfaz de registro remoto de huellas para el módulo AS608.

## Tecnologías Utilizadas
* HTML5 / CSS3 (Variables nativas, CSS Grid y Flexbox)
* JavaScript Vainilla
* `MQTT.js` (Cliente WebSocket)
* `Chart.js` (Renderizado de gráfica histórica)