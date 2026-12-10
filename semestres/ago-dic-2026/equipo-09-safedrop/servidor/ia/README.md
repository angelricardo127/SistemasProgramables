# Inteligencia artificial y captura de visitas

[captura_visitas.py](captura_visitas.py) contiene el flujo MQTT/HTTP, detección YOLO11n preentrenada y lectura QR con OpenCV/ZBar. Se inicia mediante ../mqtt_bridge.py desde el lanzador principal. Los datos locales mantienen sus rutas anteriores en servidor/resultados_visitas_v4_local/; no se versionan. El modelo yolo11n.pt se descarga localmente. No ejecutar manualmente otra instancia de captura.
