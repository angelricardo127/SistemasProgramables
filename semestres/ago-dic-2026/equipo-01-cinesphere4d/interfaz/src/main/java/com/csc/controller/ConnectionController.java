/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/controller/ConnectionController.java
 * Objetivo:  Controlar la comunicación con el ESP32: conectar, enviar la secuencia, sincronizar reproducción/pausa y probar bloques
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.controller;

import com.csc.model.ActuatorSimulator;
import com.csc.model.AiRules;
import com.csc.model.ConnectionModel;
import com.csc.model.ConnectionState;
import com.csc.model.EffectBlock;
import com.csc.model.TimelineModel;
import com.csc.model.Transport;
import com.csc.service.ActuatorLog;
import com.csc.service.BluetoothEsp32Client;
import com.csc.service.CloudStore;
import com.csc.service.Json;
import com.csc.service.Esp32Client;
import com.csc.service.SequenceSerializer;
import com.csc.service.WifiEsp32Client;
import javafx.animation.KeyFrame;
import javafx.animation.Timeline;
import javafx.application.Platform;
import javafx.util.Duration;

import java.net.ConnectException;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpTimeoutException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Controla la comunicación con el ESP32: conectar, enviar la secuencia,
 * sincronizar reproducción/pausa con el video y probar bloques sueltos.
 */
public class ConnectionController {

    private static final Pattern SSID = Pattern.compile("\"ssid\"\\s*:\\s*\"([^\"]*)\"");
    private static final Pattern ADDRESS = Pattern.compile("\"address\"\\s*:\\s*\"([^\"]*)\"");
    private static final Pattern CAM_LINK = Pattern.compile("\"cam_link\"\\s*:\\s*(true|false)");

    private final ConnectionModel connection;
    private final TimelineModel timeline;
    private Esp32Client client = new WifiEsp32Client(null);
    private final Timeline heartbeat;
    /** Lee cada 0.5 s dónde están el motor, el servo, ventiladores y difusores (vista en vivo). */
    private final Timeline outputsPoll;
    private boolean polling;
    /** Registro de eventos en la PC/Firebase (puede ser null). */
    private CloudStore store;

    public ConnectionController(ConnectionModel connection, TimelineModel timeline) {
        this.connection = connection;
        this.timeline = timeline;
        // Comprueba cada 5 s que el ESP32 sigue respondiendo
        heartbeat = new Timeline(new KeyFrame(Duration.seconds(5), e -> checkAlive()));
        heartbeat.setCycleCount(Timeline.INDEFINITE);
        outputsPoll = new Timeline(new KeyFrame(Duration.millis(500), e -> pollOutputs()));
        outputsPoll.setCycleCount(Timeline.INDEFINITE);
    }

    /** Dónde se registran los eventos de los actuadores (PC y Firebase). */
    public void setStore(CloudStore store) { this.store = store; }

    // ------------------------------------------------------------------ conexión

    public void toggleConnection() {
        if (connection.getState() == ConnectionState.CONNECTED
                || connection.getState() == ConnectionState.CONNECTING) {
            disconnect();
        } else {
            connect();
        }
    }

    public void connect() {
        client.close();
        client = connection.getTransport() == Transport.BLUETOOTH
                ? new BluetoothEsp32Client(connection.getHost(), connection.getPin())
                : new WifiEsp32Client(connection.getHost());
        Esp32Client attempt = client;
        connection.setState(ConnectionState.CONNECTING);
        connection.setMessage(connection.getTransport() == Transport.BLUETOOTH
                ? "Buscando " + client.describe() + "..."
                : "Conectando con " + client.describe() + "...");
        attempt.connect().whenComplete((body, error) -> Platform.runLater(() -> {
            if (attempt != client || connection.getState() != ConnectionState.CONNECTING) return; // cancelado
            if (error != null) {
                fail(error);
            } else {
                connection.setState(ConnectionState.CONNECTED);
                connection.setMessage("ESP32 conectado - " + client.describe() + detailsOf(body));
                updateCamera(body);
                heartbeat.play();
                updateOutputs(body);       // dónde se quedaron el motor y el servo
                outputsPoll.play();
            }
        }));
    }

    public void disconnect() {
        heartbeat.stop();
        outputsPoll.stop();
        connection.setDeviceState(null);
        if (connection.isConnected()) client.stop();
        client.close();
        connection.setState(ConnectionState.DISCONNECTED);
        connection.setMessage("Desconectado del ESP32");
        connection.clearCamera();
    }

    /** Cierra la conexión al salir de la aplicación. */
    public void shutdown() {
        heartbeat.stop();
        outputsPoll.stop();
        connection.setDeviceState(null);
        client.close();
    }


    private void pollOutputs() {
        if (!connection.isConnected() || polling) return;
        polling = true;
        Esp32Client current = client;
        current.status().whenComplete((body, error) -> Platform.runLater(() -> {
            polling = false;
            if (current != client || !connection.isConnected() || error != null) return;  // el latido avisa fallos
            updateOutputs(body);
        }));
    }

    /** Lee "outputs" del "status" del ESP32: posición real del motor (y su destino), servo, ventiladores y difusores. */
    private void updateOutputs(String body) {
        if (body == null) return;
        Map<String, Object> outputs;
        try {
            outputs = Json.obj(Json.parseObject(body), "outputs");
        } catch (RuntimeException e) {
            return;
        }
        if (outputs == null) return;
        Map<String, Object> stepper = Json.obj(outputs, "stepper");
        double deg = Json.num(stepper, "degrees", 0);
        boolean moving = stepper != null && Boolean.TRUE.equals(stepper.get("moving"));
        double target = Json.num(stepper, "target", deg);
        boolean[] diffusers = new boolean[4];
        if (outputs.get("diffusers") instanceof List<?> l) {
            for (int i = 0; i < Math.min(4, l.size()); i++) diffusers[i] = Boolean.TRUE.equals(l.get(i));
        }
        connection.setDeviceState(new ActuatorSimulator.State(deg, moving ? target : deg, moving,
                Json.num(outputs, "fans_power", 0), Json.num(outputs, "servo", ActuatorSimulator.SERVO_REST),
                diffusers));
    }
    private void checkAlive() {
        if (!connection.isConnected()) return;
        Esp32Client current = client;
        current.status().whenComplete((body, error) -> Platform.runLater(() -> {
            if (current != client || !connection.isConnected()) return;   // respuesta de una conexión anterior
            if (error != null) fail(error);
            else {
                updateCamera(body);
                updateOutputs(body);
            }
        }));
    }

    // ------------------------------------------------------------------ comandos

    /** Envía la secuencia actual al ESP32. */
    public CompletableFuture<String> uploadSequence() {
        if (!requireConnection()) return CompletableFuture.completedFuture("");
        int count = timeline.getBlocks().size();
        String warning = AiRules.checkManualScents(timeline.getBlocks());
        return track(client.uploadSequence(SequenceSerializer.toJson(timeline)),
                "Secuencia enviada (" + count + " bloques)" + (warning != null ? ". " + warning : ""))
                .thenApply(r -> { log("secuencia_enviada", Map.of("bloques", count), null); return r; });
    }

    /** Envía la secuencia y la ejecuta desde {@code fromSeconds}. */
    public void play(double fromSeconds) {
        if (!requireConnection()) return;
        String json = SequenceSerializer.toJson(timeline);
        track(client.uploadSequence(json).thenCompose(r -> client.play(fromSeconds)),
                String.format("Ejecutando en el ESP32 desde %.1f s", fromSeconds))
                .thenRun(() -> log("reproducir", Map.of("desde_s", fromSeconds), null));
    }

    public void pause() {
        if (!connection.isConnected()) return;
        track(client.pause(), "ESP32 en pausa").thenRun(() -> log("pausa", Map.of(), null));
    }

    public void stopAll() {
        if (!requireConnection()) return;
        track(client.stop(), "ESP32 detenido: salidas apagadas")
                .thenRun(() -> log("detener", Map.of(), ActuatorLog.allOff("interfaz")));
    }

    /** Ejecuta un solo bloque al instante, para probar el actuador. */
    public void test(EffectBlock block) {
        if (block == null || !requireConnection()) return;
        String event = SequenceSerializer.testEventJson(block);
        track(client.test(event),
                "Probando \"" + block.getType().getLabel() + "\" durante "
                        + String.format("%.1f s", block.getDuration()))
                .thenRun(() -> logCommand("prueba", event, "prueba"));
    }

    // ------------------------------------------------------------------ ESP32-CAM

    /**
     * Manda la red WiFi a la ESP32-CAM a través del ESP32 (por UART). La cámara la guarda y se reconecta.
     * La contraseña no se guarda en la PC ni aparece en ningún mensaje.
     */
    public void sendCameraWifi(String ssid, String password) {
        if (!requireConnection()) return;
        String name = ssid == null ? "" : ssid.trim();
        String pass = password == null ? "" : password;
        if (name.isEmpty()) {
            connection.setMessage("Escribe el nombre de la red WiFi de la cámara");
            return;
        }
        if (!pass.isEmpty() && (pass.length() < 8 || pass.length() > 64)) {
            connection.setMessage("La contraseña WiFi debe tener de 8 a 64 caracteres");
            return;
        }
        String json = "{\"ssid\":" + quote(name) + ",\"password\":" + quote(pass) + "}";
        client.camWifi(json).whenComplete((body, error) -> Platform.runLater(() -> {
            if (error != null) {
                fail(error);
                return;
            }
            connection.setCamSsid(name);
            connection.setCamIp("");
            connection.setCamWifi("connecting");
            Matcher link = CAM_LINK.matcher(body);
            boolean linked = !link.find() || Boolean.parseBoolean(link.group(1));
            connection.setMessage(linked
                    ? "Red \"" + name + "\" enviada a la cámara; se está conectando..."
                    : "Red enviada, pero el ESP32 no recibe nada de la cámara: revisa los cables UART");
        }));
    }

    /** Orden de la IA automática (evento suelto, como "Probar"); los mensajes los pone AiAutomation. */
    public void runAutomatic(String eventJson) {
        if (!connection.isConnected()) return;
        client.test(eventJson).whenComplete((body, error) -> {
            if (error != null) Platform.runLater(() -> fail(error));
            else logCommand("ia", eventJson, "ia");
        });
    }

    /** Pide a la cámara su estado actual. */
    public void refreshCamera() {
        if (!requireConnection()) return;
        client.camStatus().whenComplete((body, error) -> Platform.runLater(() -> {
            if (error != null) fail(error);
            else {
                updateCamera(body);
                updateOutputs(body);
            }
        }));
    }

    /** Lee los campos cam_* de la respuesta "status" del ESP32. */
    private void updateCamera(String body) {
        if (body == null) return;
        Matcher link = CAM_LINK.matcher(body);
        if (!link.find()) {
            connection.clearCamera();     // firmware sin cámara (CAM_ENABLED = False)
            return;
        }
        connection.setCamLink(Boolean.parseBoolean(link.group(1)));
        connection.setCamWifi(jsonText(body, "cam_wifi", "unknown"));
        connection.setCamSsid(jsonText(body, "cam_ssid", ""));
        connection.setCamIp(jsonText(body, "cam_ip", ""));
        connection.setCamError(jsonText(body, "cam_error", ""));
    }

    private static String jsonText(String body, String key, String fallback) {
        Matcher m = Pattern.compile("\"" + key + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"").matcher(body);
        return m.find() ? m.group(1).replace("\\\"", "\"").replace("\\\\", "\\") : fallback;
    }

    /** Texto JSON entre comillas, con los caracteres especiales escapados. */
    private static String quote(String s) {
        StringBuilder sb = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                default -> {
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
                }
            }
        }
        return sb.append('"').toString();
    }

    // ------------------------------------------------------------------ registro (PC / Firebase)

    private void log(String type, Map<String, Object> extra, Map<String, Object> devices) {
        if (store == null) return;
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("tipo", type);
        e.put("medio", connection.getTransport().name());
        e.putAll(extra);
        store.logEvent(e, devices);
    }

    /** Evento suelto (prueba o IA): se guarda la orden y qué actuadores encendió. */
    private void logCommand(String type, String eventJson, String source) {
        if (store == null) return;
        Map<String, Object> devices = ActuatorLog.devicesFor(eventJson, source);
        Map<String, Object> extra = new LinkedHashMap<>();
        extra.put("actuadores", ActuatorLog.summary(devices));
        extra.put("orden", eventJson);
        log(type, extra, devices);
    }

    // ------------------------------------------------------------------ utilidades

    private boolean requireConnection() {
        if (connection.isConnected()) return true;
        connection.setMessage("Primero conéctate al ESP32");
        return false;
    }

    private CompletableFuture<String> track(CompletableFuture<String> future, String okMessage) {
        return future.whenComplete((body, error) -> Platform.runLater(() -> {
            if (error != null) fail(error);
            else connection.setMessage(okMessage);
        }));
    }

    private void fail(Throwable error) {
        Throwable cause = error instanceof CompletionException && error.getCause() != null ? error.getCause() : error;
        heartbeat.stop();
        outputsPoll.stop();
        connection.setDeviceState(null);
        connection.setState(ConnectionState.ERROR);
        String reason;
        if (cause instanceof HttpConnectTimeoutException || cause instanceof ConnectException) {
            reason = "no se encontró el ESP32 en " + client.describe()
                    + ". ¿Estás conectado a la red WiFi \"CineSphere\"?";
        } else if (cause instanceof HttpTimeoutException) {
            reason = "el ESP32 no respondió a tiempo";
        } else {
            reason = cause.getMessage() != null ? cause.getMessage() : cause.getClass().getSimpleName();
        }
        connection.setMessage("Error de conexión: " + reason);
    }

    private static String detailsOf(String body) {
        if (body == null) return "";
        Matcher m = SSID.matcher(body);
        if (m.find()) return " (red " + m.group(1) + ")";
        m = ADDRESS.matcher(body);
        return m.find() ? " (" + m.group(1) + ")" : "";
    }
}
