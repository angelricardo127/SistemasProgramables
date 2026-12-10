# K9 Rescue Cam — Perchera de exploración canina

> **Semestre:** ago-dic-2026  
> **Materia:** Sistemas Programables — ISC TecNM León  
> **Video Demostrativo:** https://www.youtube.com/watch?v=2u9wLLApnMk

### Integrantes

| Nombre | Matrícula | Rol | GitHub |
| :--- | :---: | :--- | :--- |
| Monserrat Lagos Guerrero | 23240348 | 🔧 Firmware ESP32 / 🔩 Hardware y Carcasa / 📝 Documentación | [@MonserratLagosGuerrero](https://github.com/MonserratLagosGuerrero) |
| Ian Alberto Vargas Martínez | 23240371 | 🧠 Servidor Python/IA / ☁️ Firebase e Interfaz / 📝 Documentación | [@23240371-hub](https://github.com/23240371-hub) |

---

## Descripción General

**K9-Locate & Care** ayuda a los dueños de mascotas a proteger y localizar a sus perros cuando se asustan o se extravían fuera de casa. Resuelve el problema de la pérdida de ubicación y el desconocimiento del estado físico y ambiental del canino mediante el monitoreo continuo de su geolocalización GPS, temperatura ambiental, nivel de actividad y ritmo cardíaco para detectar estrés elevado. A diferencia de los collares rastreadores convencionales, este chaleco inteligente IoT integra visión artificial en vivo mediante una ESP32-CAM para identificar si el perro se encuentra cerca de personas y permite interactuar físicamente a distancia mediante llamados sonoros y un dispensador automático de premios al retornar.

---

## Arquitectura General - K9-Locate & Care
<img width="1016" height="581" alt="WhatsApp Image 2026-11-30 at 9 31 18 PM" src="https://github.com/user-attachments/assets/47b41496-ba3b-42ac-a2dc-5d655126da1c" />

El diagrama muestra cómo viajan tanto los datos de los sensores como el video y las órdenes dentro de **K9-Locate & Care**, conectando cinco bloques principales:

- **ESP32 (Control Principal):** Es el cerebro que va en la perchera y se encarga de leer cada 2 segundos los cuatro sensores: temperatura y humedad (**DHT11** en GPIO 32), movimiento (**MPU6050** en SDA 14 / SCL 15), ritmo cardíaco y oxigenación (**MAX30100** en SDA 21 / SCL 22) y ubicación (**GPS NEO-6M** en TX 18 / RX 19). Además, controla los dos actuadores físicos: el dispensador de premios (**Servo SG90** en GPIO 4) y la alerta sonora (**Buzzer Activo** en GPIO 25).
- **ESP32-CAM (Sistema de Visión):** Funciona de manera independiente para no saturar la placa principal. Captura fotografías continuamente a través de un servidor HTTP local (`:8080/foto`) y envía esos cuadros (*frames*) por Wi-Fi hacia la computadora.
- **Servidor Python e Inteligencia Artificial:** Recibe las imágenes de la ESP32-CAM y las procesa en tiempo real con **Python y OpenCV** en tres pasos: primero detecta si hay un rostro (**YuNet**), luego saca su firma biométrica (**SFace**) y finalmente lo compara para saber si es un familiar registrado o un **Desconocido**. Si aparece una persona desconocida por más de **10 segundos**, el servidor dispara automáticamente una alerta (`buzzer_on`).
- **Bróker MQTT (con autenticación):** Comunica a la perchera con el servidor mediante usuario y contraseña (en lugar de acceso anónimo público) usando dos canales:
  - `k9locate_cookie/telemetria`: por aquí suben cada 2 segundos los datos de signos vitales y GPS desde la ESP32.
  - `k9locate_cookie/comandos`: por aquí bajan las órdenes hacia la ESP32 para activar o apagar el silbato (buzzer) o soltar un premio con el servo.
- **Página Web y Base de Datos (Firebase):** El servidor manda el video ya procesado con los recuadros de la IA y el estado de las alertas hacia la página web (`interfaz/index.html`), donde se visualizan junto con los signos vitales, el GPS y las gráficas. Desde la web se pueden accionar los comandos manuales (activar/apagar silbato, dispensar premio y apagar alerta) y toda la información se guarda en **Cloud Firestore** (`k9-locate-care`) dentro de `estado_actual` y `eventos`, exigiendo inicio de sesión con **Firebase Authentication** para proteger las coordenadas GPS.

---

## Estructura del Repositorio

```text
equipo-21-k9rescuecam/
├── docs/
│   └── Reporte_Final.pdf
├── firebase/
│   ├── esquema.md                              
│   ├── firestore.rules                         
│   ├── Vista_Firebase_estado_actual.png     
│   ├── Vista_Firebase_eventos.png              
│   └── Vista_Firestore_Reglas.png
├── firmware/
│   ├── cam/
│   │   ├── cam_app.py
│   │   ├── config_ejemplo.py
│   │   └── main.py
│   ├── hal/
│   │   ├── actuadores.py
│   │   ├── max30100.py
│   │   └── sensores.py
│   ├── config_ejemplo.py
│   └── main.py
├── hardware/
│   ├── Diagrama de arquitectura.jpeg
│   └── Diagrama_Conexiones.jpg
├── interfaz/
│   └── index.html
├── media/
│   ├── evidencia-mqtt-conectado.png
│   ├── evidencia-servidor-arranque.png
│   ├── interfaz-login.png
│   ├── prototipo-frontal.jpeg
│   ├── prototipo-interior.jpeg
│   └── prototipo-superior.jpeg
├── servidor/
│   ├── IA/
│   │   ├── dataset/
│   │   │   └── Instrucciones.txt
│   │   ├── __init__.py
│   │   ├── analizador_ia.py
│   │   ├── capturar_rostros.py
│   │   └── controlador_arnes.py
│   ├── config_ejemplo.py
│   ├── mosquitto.conf
│   ├── mqtt_bridge.py
│   └── requirements.txt
├── .gitignore
└── README.md
```

## 🔌 Diagrama de Conexiones y Tabla HAL

<img width="2752" height="1536" alt="Gemini_Generated_Image_2vduc2vduc2vduc2 (1)" src="https://github.com/user-attachments/assets/4cc32e23-97b1-445c-bea8-1a4834f33db8" />

### Tabla HAL (Hardware Abstraction Layer)

| Componente y Tipo | Pin ESP32 (GPIO) | Interfaz / Función | Tópico Publicación | Tópico Suscripción | Unidad y Rango |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DHT11** (Sensor Temp/Hum) | GPIO 32 (D32) | Entrada Digital | `k9locate_cookie/telemetria` | — | °C (0 a 50) / % (20 a 90) |
| **MPU6050** (Acelerómetro/IMU) | GPIO 14 (SDA), GPIO 15 (SCL) | Bus I2C 0 | `k9locate_cookie/telemetria` | — | g (-16 a 16) |
| **MAX30100** (Pulso y SpO2) | GPIO 21 (SDA), GPIO 22 (SCL) | Bus I2C 1 | `k9locate_cookie/telemetria` | — | BPM (30 a 220) / % SpO2 |
| **GPS NEO-6M** (Ubicación) | GPIO 18 (TX), GPIO 19 (RX) | Serial UART | `k9locate_cookie/telemetria` | — | Grados (-180 a 180) |
| **Buzzer Activo** (Actuador) | GPIO 25 (D25) | Salida Digital / PWM | — | `k9locate_cookie/comandos` | Estado (`0` / `1`) |
| **Servomotor SG90** (Actuador) | GPIO 4 (D4) | Salida PWM (50 Hz) | — | `k9locate_cookie/comandos` | Grados (0° a 90°) |
| **ESP32-CAM OV2640** (Cámara) | Conector FPC dedicado | Bus paralelo / HTTP | Stream HTTP (`:8080/foto`) | — | JPEG (cuadros/s) |

### Tabla ESP32 Principal

| Componente | Pin / Cable Componente | Pin ESP32 (GPIO) | Tipo de Pin / Función | Notas de Alimentación / Conexión |
| :--- | :--- | :--- | :--- | :--- |
| Servomotor SG90 | Señal (Naranja / Amarillo) | GPIO 4 (D4) | Salida PWM | Frecuencia 50Hz para compuerta de premios (0° - 90°) |
| Servomotor SG90 | VCC (Rojo) | VIN (5V) | Alimentación 5V | Alimentar desde línea estable de 5V |
| Servomotor SG90 | GND (Marrón / Negro) | GND | Tierra Común | Compartir GND con la ESP32 |
| Buzzer Activo | Positivo (+ / Señal) | GPIO 25 (D25) | Salida Digital / PWM | Alerta sonora y silbato de llamado |
| Buzzer Activo | Negativo (- / GND) | GND | Tierra Común | Conectar a cualquier pin GND |
| Sensor DHT11 | Data / Señal | GPIO 32 (D32) | Entrada Digital | Lectura de temperatura y humedad ambiental |
| Sensor DHT11 | VCC (+) / GND (-) | 3.3V / GND | Alimentación / Tierra | Operación estable a 3.3V |
| Sensor MPU6050 | SDA / SCL | GPIO 14 / GPIO 15 | Bus I2C | Lectura de movimiento y actividad del perro |
| Sensor MPU6050 | VCC / GND | 3.3V / GND | Alimentación / Tierra | Alimentar con 3.3V de la ESP32 |
| Sensor MAX30100 | SDA / SCL | GPIO 21 / GPIO 22 | Bus I2C | Lectura de ritmo cardíaco (BPM) y SpO2 |
| Sensor MAX30100 | VIN / GND | 3.3V / GND | Alimentación / Tierra | Alimentar con 3.3V estables |
| Módulo GPS NEO-6M | TX / RX | GPIO 18 / GPIO 19 | Comunicación Serial UART | Envío de coordenadas de ubicación en vivo |
| Módulo GPS NEO-6M | VCC (+) / GND (-) | 3.3V o 5V / GND | Alimentación / Tierra | Conexión a tierra común del sistema |

### Tabla ESP32-CAM

| Componente | Pin / Cable Componente | Pin ESP32-CAM | Tipo de Pin / Función | Notas de Alimentación / Modo |
| :--- | :--- | :--- | :--- | :--- |
| Cámara OV2640 | Flex Ribbon 24-pin | Conector FPC Dedicado | Bus Paralelo Cámara | Asegurar seguro marrón/negro del socket |
| Módulo Alimentación | VCC / 5V (+) | 5V / VCC | Alimentación 5V Directa | CRÍTICO: Alimentar con 5V reales (mín. 500mA - 1A) |
| Módulo Alimentación | GND (-) | GND | Tierra Común | Conectar a GND general del sistema |
| Programador FTDI USB | TX (FTDI) | U0RX / GPIO 3 | Comunicación Serial RX | Para carga de código / logs seriales (115200 baudios) |
| Programador FTDI USB | RX (FTDI) | U0TX / GPIO 1 | Comunicación Serial TX | Para carga de código / logs seriales |
| Modo Flasheo (Opcional) | GPIO 0 | GND | Modo Bootloader | Puente a GND SOLO para flashear. Desconectar en uso normal |

### Tabla de Componentes

| Ítem | Componente / Módulo | Cantidad | Función en el Sistema K9-Locate | Especificaciones Recomendadas | Costo |
| :--- | :--- | :---: | :--- | :--- | :---: |
| 1 | Tarjeta ESP32 WROOM-32 | 1 | Controlador Principal de Sensores y Actuadores | 30 Pines, microUSB / USB-C | $120 |
| 2 | Tarjeta ESP32-CAM OV2640 | 1 | Captura y transmisión de video en tiempo real | Incluye cámara OV2640 con conector FPC | $250 |
| 3 | Módulo GPS NEO-6M | 1 | Geolocalización y seguimiento en tiempo real | Comunicación UART, antena cerámica incluida | $95 |
| 4 | Sensor Ritmo Cardíaco MAX30100 | 1 | Medición de pulso (BPM) y oxigenación (SpO2) | Interfaz I2C, sensor óptico de pulso | $85 |
| 5 | Servomotor SG90 9g | 1 | Compuerta dispensadora de premios | 5V, Frecuencia 50Hz, torque 1.8 kg-cm | $45 |
| 6 | Buzzer Activo 5V | 1 | Silbato auditivo / Alerta sonora | Activación por señal digital/PWM | $10 |
| 7 | Sensor DHT11 | 1 | Monitoreo de Temperatura y Humedad | Módulo con resistencia pull-up integrada | $35 |
| 8 | Sensor MPU6050 (GY-521) | 1 | Detección de Movimiento / Inclinación (Acelerómetro) | I2C (SDA/SCL), 3.3V | $40 |
| 9 | Fuente / Power Bank 5V (2A) | 1 | Alimentación estable para ambas placas | Evita caídas de voltaje en arranque de cámara/servo | $150 |
| 10 | Cables Jumper Dupont | 1 | Conexiones físicas del arnés | Hembra-Hembra y Macho-Hembra | $45 |
| **—** | **Total** | **—** | **Presupuesto del prototipo final** | **—** | **$875** |

### Justificación de Hardware (4 sensores y 2 actuadores)

El sistema integra **4 sensores activos** (DHT11, MPU6050, MAX30100 y GPS NEO-6M), además de la cámara **ESP32-CAM (OV2640)**, y **2 actuadores físicos** (buzzer activo y servomotor SG90).

En el diseño inicial se contempló un tercer actuador (motor de vibración háptica); sin embargo, se decidió retirarlo priorizando el bienestar animal y la estabilidad del prototipo, sin vibraciones mecánicas dentro de la carcasa se evitan falsas lecturas en el acelerómetro (**MPU6050**) y pérdida de contacto en el sensor de pulso (**MAX30100**).

---

## 🧠 Inteligencia Artificial, Base de Datos y Seguridad
- **Alcance del reconocimiento:** Este sistema está configurado para reconocer a **dos usuarios registrados (Monse e Ian)** mediante sus carpetas en `servidor/IA/dataset/`. Por privacidad biométrica las fotografías no se suben al repositorio; en su lugar se incluye `servidor/IA/dataset/Instrucciones.txt`, donde se explica cómo generar las imágenes localmente.
- **Reconocimiento Facial (OpenCV + YuNet + SFace):** El servidor en Python solicita los cuadros desde la ESP32-CAM (`:8080/foto`). Utiliza **YuNet** para ubicar rostros en la imagen y **SFace** para extraer su firma biométrica de 128 dimensiones y compararla contra los perfiles generados localmente. Si se detecta a un **Desconocido** durante más de 10 segundos continuos, el servidor publica la orden `buzzer_on` por MQTT (y por respaldo HTTP local) y lanza una alerta en la página web.
- **Generación local del dataset (privacidad biométrica):** Por seguridad, las fotos de rostros y los modelos `.onnx` están excluidos del repositorio con `.gitignore`. Para generarlos localmente, enciende la ESP32-CAM, ejecuta `python servidor/IA/capturar_rostros.py`, escribe el nombre de la persona y captura de 25 a 30 fotos (ver `servidor/IA/dataset/Instrucciones.txt`). Los modelos **YuNet** y **SFace** se descargan automáticamente al iniciar el servidor.
- **Acceso a Firebase (GPS):** Las reglas reales de Cloud Firestore en [`firebase/firestore.rules`](firebase/firestore.rules) restringen la lectura y escritura de `estado_actual` (donde se almacena la ubicación GPS) y el registro en `eventos` exclusivamente al usuario dueño autenticado mediante su identificador único (`request.auth != null && request.auth.uid == "UID_DEL_DUEÑO"`).
  ![Reglas publicadas en Cloud Firestore](firebase/Vista_Firestore_Reglas.png)
- **Credenciales de red y MQTT:** Las contraseñas reales de Wi-Fi y del bróker MQTT se guardan en archivos locales `config.py` excluidos en `.gitignore`; el repositorio solo incluye las plantillas `config_ejemplo.py` con valores genéricos (`TU_RED` / `TU_CONTRASEÑA`). Además, la conexión MQTT soporta usuario y contraseña para proteger la telemetría frente a brókeres públicos anónimos.

---

## 🚀 Instalación y Ejecución

1. **Configurar credenciales locales en las ESP32:**
   Copia `firmware/config_ejemplo.py` como `firmware/config.py` (y haz lo mismo dentro de `firmware/cam/`) colocando tu red Wi-Fi y credenciales del bróker MQTT local antes de cargar el código a las placas.

2. **Configurar el bróker Mosquitto con autenticación:**
   Crea el archivo de contraseñas local con `mosquitto_passwd.exe -c "C:\Program Files\mosquitto\passwd.txt" TU_USUARIO` y levanta el bróker desde `servidor/` usando `mosquitto.exe -c mosquitto.conf -v` (`allow_anonymous false`).

3. **Configurar Firebase (reglas, autenticación y `apiKey` web):**
   En la Consola de Firebase, publica las reglas de `firebase/firestore.rules` en **Firestore Database → Reglas** (reemplazando el UID por el de tu usuario dueño). Después, entra a **Authentication → Sign-in method**, activa **Correo electrónico y contraseña**, y en la pestaña **Users** crea el usuario del dueño. Finalmente, ve a **Configuración del proyecto → General → Tus apps**, registra una app **Web (`</>`)** y copia tu `apiKey` (y demás campos de `firebaseConfig`) dentro del bloque `<script type="module">` de `interfaz/index.html`.

4. **Configurar credenciales e IPs del servidor Python:**
   Copia `servidor/config_ejemplo.py` como `servidor/config.py` y coloca `MQTT_BROKER`, `MQTT_PORT`, `MQTT_USER`, `MQTT_PASSWORD`, `IP_CAMARA` e `IP_PRINCIPAL` (verifica también `ESP32_MAIN_IP` en `interfaz/index.html`).

5. **Instalar dependencias del servidor Python:**
   ```bash
   cd servidor
   pip install -r requirements.txt
   ```

6. **Generar el dataset de rostros (para primera vez):**
   Ejecuta `python IA/capturar_rostros.py` siguiendo `servidor/IA/dataset/Instrucciones.txt`.

7. **Ejecutar el servidor de visión artificial y puente MQTT:**
   ```bash
   python mqtt_bridge.py
   ```

8. **Encender el prototipo y abrir la interfaz:**
Alimenta la ESP32 Principal y la ESP32-CAM con la Power Bank de 5V/2A, abre http://localhost:5000 e inicia sesión con tu usuario de Firebase Authentication para ver el video con IA, la telemetría, el mapa GPS y el registro en Firestore.

---

## 📸 Evidencia del Prototipo Final

### Vista Frontal
![Prototipo Frontal](media/prototipo-frontal.jpeg)

### Vista Superior
![Prototipo Superior](media/prototipo-superior.jpeg)

### Distribución Interna de Componentes
![Prototipo Interior](media/prototipo-interior.jpeg)


## 📸 Evidencia del Prototipo Final con Mascota

<img width="400" height="400" alt="image" src="https://github.com/user-attachments/assets/588b9fcb-a1aa-4cd0-962e-62a38d645a29" />

<img width="400" height="400" alt="image" src="https://github.com/user-attachments/assets/0705b6e6-7b6b-4aa3-bc89-c457061e2dfa" />

## Sistema en Operación (IA y Dashboard Web)
Aqui al entrar a la pagina web, nos pide el inicio de sesión con Firebase Authentication
![Interfaz de inicio de sesión](media/interfaz-login.png)

Aqui probamos lo que viene siendo la IA donde reconoce el rostro de la dueña de la mascota
<img width="600" height="400" alt="image" src="https://github.com/user-attachments/assets/8a6fffc2-62c2-49c7-9772-c7bcf2f31f07" />

Y aqui donde no reconoce quien es, mostrando "Desconocido"
<img width="600" height="400" alt="image" src="https://github.com/user-attachments/assets/68d3dfdd-8ebd-49a3-9559-8b4008af92ba" />

Aqui podemos ver el apartado de la página web donde podemos ver: las pulsaciones, la temperatura, si está en movimiento y las coordenadas
<img width="600" height="400" alt="image" src="https://github.com/user-attachments/assets/f42050e8-b6c4-472c-b070-2ee314a0e8f3" />

Aquí podemos ver el apartado del GPS y podemos ver su ubicación exacta
<img width="1600" height="773" alt="image" src="https://github.com/user-attachments/assets/7711a9a5-5d4d-49ad-bb58-85491270bbcc" />

Aquí podemos ver el historial de las pulsaciones que registra por minuto
<img width="1600" height="777" alt="image" src="https://github.com/user-attachments/assets/0dab5d82-ac18-4572-baef-09af953af13d" />

### Validación de Arranque y Conexión MQTT Local
![Arranque del servidor desde entorno virtual](media/evidencia-servidor-arranque.png)
![Estado conectado en Mosquitto local](media/evidencia-mqtt-conectado.png)

## ⚠️ Limitaciones Conocidas
- **Inicio de sesión con `prompt()`:** La autenticación con Firebase en `interfaz/index.html` utiliza cuadros `prompt()` del navegador como solución funcional para el prototipo; en una versión de producción se sustituiría por un formulario de inicio de sesión dedicado.
- **Comandos HTTP sin autenticación:** El canal de respaldo por HTTP directo hacia la ESP32 principal (`controlador_arnes.py` e `interfaz/index.html`) no cuenta con autenticación y está pensado únicamente para operar dentro de la red local privada; la comunicación remota principal se realiza mediante el bróker MQTT con usuario y contraseña.
---