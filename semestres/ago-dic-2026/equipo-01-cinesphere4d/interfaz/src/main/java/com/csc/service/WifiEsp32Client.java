/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/WifiEsp32Client.java
 * Objetivo:  Cliente HTTP para el ESP32 en modo WiFi (red propia "CineSphere", 192.168.4.1)
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;

/**
 * Cliente HTTP para el servidor MicroPython del ESP32 en modo WIFI
 * (red WiFi propia "CineSphere", IP 192.168.4.1). En el firmware: COMM_MODE = "WIFI".
 *
 * Endpoints: GET /status, POST /sequence, /play, /pause, /stop, /test, /cam_wifi, /cam_status
 */
public class WifiEsp32Client implements Esp32Client {

    public static final String DEFAULT_HOST = "192.168.4.1";
    private static final Duration TIMEOUT = Duration.ofSeconds(4);

    private final HttpClient http = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofSeconds(3))
            .build();

    private final String host;

    public WifiEsp32Client(String host) {
        this.host = host == null || host.isBlank() ? DEFAULT_HOST : host.trim();
    }

    @Override
    public CompletableFuture<String> connect() { return status(); }

    @Override
    public CompletableFuture<String> status() {
        return send(HttpRequest.newBuilder(uri("/status")).timeout(TIMEOUT).GET().build());
    }

    @Override
    public CompletableFuture<String> uploadSequence(String json) { return post("/sequence", json); }

    @Override
    public CompletableFuture<String> play(double fromSeconds) {
        return post("/play", String.format(Locale.ROOT, "{\"time\":%.3f}", fromSeconds));
    }

    @Override
    public CompletableFuture<String> pause() { return post("/pause", "{}"); }

    @Override
    public CompletableFuture<String> stop() { return post("/stop", "{}"); }

    @Override
    public CompletableFuture<String> test(String eventJson) { return post("/test", eventJson); }

    @Override
    public CompletableFuture<String> camWifi(String json) { return post("/cam_wifi", json); }

    @Override
    public CompletableFuture<String> camStatus() { return post("/cam_status", "{}"); }

    @Override
    public void close() { }

    @Override
    public String describe() { return host; }

    private CompletableFuture<String> post(String path, String json) {
        HttpRequest request = HttpRequest.newBuilder(uri(path))
                .timeout(TIMEOUT)
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json))
                .build();
        return send(request);
    }

    private CompletableFuture<String> send(HttpRequest request) {
        return http.sendAsync(request, HttpResponse.BodyHandlers.ofString())
                .thenApply(response -> {
                    if (response.statusCode() / 100 != 2) {
                        throw new CompletionException(new IOException(
                                "HTTP " + response.statusCode() + ": " + response.body()));
                    }
                    return response.body();
                });
    }

    private URI uri(String path) {
        String h = host;
        if (!h.startsWith("http://") && !h.startsWith("https://")) h = "http://" + h;
        return URI.create(h + path);
    }
}
