/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/Esp32Client.java
 * Objetivo:  Interfaz común (asíncrona) de los canales de comunicación con el ESP32: Bluetooth y WiFi
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import java.util.concurrent.CompletableFuture;

/**
 * Canal de comunicación con el ESP32. Hay dos implementaciones con las mismas órdenes:
 * {@link BluetoothEsp32Client} (BLE con PIN) y {@link WifiEsp32Client} (HTTP por la red WiFi propia).
 * Todas las llamadas son asíncronas para no bloquear la interfaz; cada una devuelve
 * la respuesta JSON del ESP32 o falla con una {@link java.io.IOException}.
 *
 * Órdenes:
 *   status     estado del ESP32
 *   sequence   carga la secuencia completa (JSON de {@link SequenceSerializer})
 *   play       {"time": t}  empieza a ejecutar la secuencia desde t segundos
 *   pause      pausa y apaga las salidas
 *   stop       detiene y apaga todo
 *   test       ejecuta un único evento al instante
 *   cam_wifi   {"ssid": ..., "password": ...}  el ESP32 manda la red WiFi a la ESP32-CAM por UART
 *   cam_status estado de la ESP32-CAM (enlace, WiFi, IP)
 */
public interface Esp32Client {

    /** Abre la conexión (si hace falta) y devuelve el estado del ESP32. */
    CompletableFuture<String> connect();

    CompletableFuture<String> status();

    CompletableFuture<String> uploadSequence(String json);

    CompletableFuture<String> play(double fromSeconds);

    CompletableFuture<String> pause();

    CompletableFuture<String> stop();

    CompletableFuture<String> test(String eventJson);

    /** Manda la red WiFi a la ESP32-CAM (a través del ESP32). {@code json} = {"ssid":...,"password":...}. */
    CompletableFuture<String> camWifi(String json);

    /** Pide el estado de la ESP32-CAM (a través del ESP32). */
    CompletableFuture<String> camStatus();

    /** Cierra la conexión (no hace nada en WiFi). */
    void close();

    /** Texto corto para los mensajes de la interfaz, p. ej. "192.168.4.1" o "Bluetooth CineSphere". */
    String describe();
}
