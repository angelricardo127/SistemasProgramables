# Interfaz Web — Dashboard AuraBot

Panel de monitoreo y control remoto en tiempo real conectado a **Firebase Realtime Database** (`aurabot-4ba95-default-rtdb`).

## Estructura de archivos

| Archivo | Descripción |
| :--- | :--- |
| `index.html` | Estructura semántica del centro de mando y tarjetas de telemetría |
| `style.css` | Hoja de estilos responsiva en tema oscuro con indicadores de estado |
| `app.js` | Lógica modular con Firebase Web SDK v10 (`onValue`, `set`, `limitToLast`) |

## Funcionalidades

1. **Telemetría y Presencia en Vivo:** Monitoreo unidireccional en tiempo real desde `/sensores/telemetria` (distancia ultrasónica, nivel de luz LDR y estado del sensor PIR) y `/presencia/actual` (identidad detectada por visión artificial).
2. **Bitácora de Alertas (IA):** Consulta los últimos 5 eventos registrados en `/alertas` ordenados del más reciente al más antiguo.

## Cómo ejecutar localmente

Al utilizar módulos ES6 (`type="module"`), debe abrirse mediante un servidor HTTP local:

1. Abrir la carpeta `interfaz/` en **Visual Studio Code**.
2. Iniciar la extensión **Live Server** (clic derecho en `index.html` → *Open with Live Server*).
3. Acceder desde el navegador a `http://localhost:5500`.