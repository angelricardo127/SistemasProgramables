/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/controller/AiAutomation.java
 * Objetivo:  IA automática: leer la escena que detecta la IA y mandar al ESP32 los efectos según AiRules dentro de un bloque "IA automática"
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.controller;

import com.csc.model.AiRules;
import com.csc.model.ConnectionModel;
import com.csc.model.EffectBlock;
import com.csc.model.EffectType;
import com.csc.model.TimelineModel;
import com.csc.service.ActuatorLog;
import com.csc.service.CameraViewer;
import com.csc.service.CloudStore;
import com.csc.service.Json;
import javafx.animation.KeyFrame;
import javafx.animation.Timeline;
import javafx.application.Platform;
import javafx.beans.property.BooleanProperty;
import javafx.beans.property.SimpleBooleanProperty;
import javafx.util.Duration;

import java.io.File;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * IA automática: mientras el video se reproduce y el cursor está dentro de un bloque "IA automática",
 * cada medio segundo la IA (servidor/ia/deteccion_efectos.py) analiza el cuadro actual del propio video
 * (con "Probar", sin video, lo que ve la cámara) y, según {@link AiRules},
 * manda al ESP32 los efectos (difusores, ventiladores y motor) como órdenes "test".
 * Cada cambio de escena y cada efecto que activa queda en el historial ({@link CloudStore#logAi}: PC y Firebase).
 */
public class AiAutomation {

    private static final String[] KEYS = {"citrico", "mar", "humo_viento"};

    private final TimelineModel timeline;
    private final ConnectionModel connection;
    private final ConnectionController controller;
    private final CameraViewer viewer;
    private final BooleanSupplier playing;
    private final AiRules rules = new AiRules();
    private final Timeline ticker;
    private volatile boolean fetching;
    private volatile boolean ensuring;
    private long lastEnsure;
    private boolean wasActive;
    private CloudStore store;
    private Supplier<File> videoFile = () -> null;
    private volatile boolean pinging;
    private long lastPing;
    /** Esperar 90 s entre olores al reproducir (casilla del bloque IA). */
    private final BooleanProperty scentGap = new SimpleBooleanProperty(true);
    private String lastScene = "";
    /** "Probar" de un bloque IA: reglas sin la espera de 90 s entre olores y cuánto dura la prueba. */
    private final AiRules testRules = new AiRules(false);
    private volatile boolean testMode;
    private double testSeconds;
    private long testDeadline;          // 0 = la prueba aún no empieza a contar (la IA está arrancando)

    public AiAutomation(TimelineModel timeline, ConnectionModel connection, ConnectionController controller,
                        CameraViewer viewer, BooleanSupplier playing) {
        this.timeline = timeline;
        this.connection = connection;
        this.controller = controller;
        this.viewer = viewer;
        this.playing = playing;
        ticker = new Timeline(new KeyFrame(Duration.millis(500), e -> tick()));
        ticker.setCycleCount(Timeline.INDEFINITE);
        ticker.play();
    }

    public void stop() { ticker.stop(); }

    /** Dónde guardar el historial de la IA y qué video está abierto (la IA analiza sus cuadros al reproducir). */
    public void setHistory(CloudStore store, Supplier<File> videoFile) {
        this.store = store;
        this.videoFile = videoFile;
    }

    /** true = al reproducir, los olores de la IA esperan 90 s entre uno y otro (y respecto a los bloques manuales). */
    public BooleanProperty scentGapProperty() { return scentGap; }

    /**
     * "Probar" de un bloque "IA automática" (inspector): la IA activa los efectos durante lo que dura el bloque,
     * sin video ni cursor, con las mismas reglas pero sin la espera de 90 s entre olores. El tiempo empieza a
     * contar cuando la IA de la cámara ya responde (al arrancar tarda unos segundos).
     */
    public void test(double seconds) {
        if (!connection.isConnected()) {
            connection.setMessage("Conecta el ESP32 para probar la IA");
            return;
        }
        testSeconds = Math.max(0.5, seconds);
        testDeadline = 0;
        testRules.reset();
        leave();
        lastEnsure = 0;
        testMode = true;
        connection.setMessage(String.format(java.util.Locale.ROOT,
                "Probando \"IA automática\" durante %.1f s: arrancando la IA de la cámara...", testSeconds));
    }

    /** Termina la prueba de IA (al detener todo). */
    public void cancelTest() {
        if (!testMode) return;
        testMode = false;
        leave();
    }

    private void tick() {
        if (testMode && testDeadline > 0 && System.currentTimeMillis() >= testDeadline) {
            testMode = false;
            leave();
            connection.setMessage("Prueba de \"IA automática\" terminada");
        }
        boolean test = testMode;
        boolean hasAiBlocks = timeline.getBlocks().stream().anyMatch(b -> b.getType().isAutomatic());
        File video = videoFile.get();
        if (!test && (!hasAiBlocks || !playing.getAsBoolean())) {
            leave();
            // Con bloques de IA y un video abierto, la IA se arranca desde antes (tarda ~10 s en cargar)
            // para que ya esté lista al dar play; el ping la mantiene viva mientras el video está en pausa.
            if (hasAiBlocks && video != null) keepServerReady(true);
            return;
        }
        keepServerReady(false);
        double t = timeline.getPlayheadTime();
        boolean inside = test || timeline.getBlocks().stream()
                .anyMatch(b -> b.getType().isAutomatic() && t >= b.getStart() && t < b.getEnd());
        boolean dryRun = !test && !connection.isConnected();      // sin ESP32: se analiza y se registra lo que se enviaría
        if (!inside) {
            leave();
            return;
        }
        if (!wasActive && !test) connection.setMessage(video != null
                ? "IA automática activa: analizando el video..." + (dryRun ? " (ESP32 sin conectar: solo registro)" : "")
                : "IA automática activa: observando la cámara...");
        wasActive = true;
        if (fetching) return;
        fetching = true;
        double manualScentAgo = test ? 1e9 : manualScentAgo(t);
        AiRules active = test ? testRules : rules;
        rules.setScentGap(scentGap.get());
        // Al reproducir, la IA analiza el cuadro actual del propio video; "Probar" (sin video) usa la cámara
        boolean fromVideo = !test && video != null;
        Supplier<String> source = fromVideo ? () -> CameraViewer.classifyVideo(video, t) : CameraViewer::fetchStatus;
        CompletableFuture.supplyAsync(source).thenAccept(json -> Platform.runLater(() -> {
            fetching = false;
            if (json == null) {
                connection.setMessage("IA automática: esperando a que arranque la IA (tarda unos segundos)...");
                return;
            }
            String error = jsonError(json);
            if (error != null) {
                connection.setMessage("IA automática: " + error);
                return;
            }
            if (!test && !playing.getAsBoolean()) return;      // se pausó mientras la IA analizaba
            if (test && testMode && testDeadline == 0) {      // la IA ya responde: empieza a contar la prueba
                testDeadline = System.currentTimeMillis() + Math.round(testSeconds * 1000);
                connection.setMessage(String.format(java.util.Locale.ROOT,
                        "Probando \"IA automática\" durante %.1f s: observando la cámara...", testSeconds));
            }
            boolean offline = !connection.isConnected();
            Map<String, Double> prob = parse(json);
            List<String> activated = new ArrayList<>();
            List<String> messages = new ArrayList<>();
            Map<String, Object> devices = new LinkedHashMap<>();
            for (AiRules.Action a : active.update(prob, System.nanoTime() / 1e9, manualScentAgo)) {
                if (a.eventJson() != null) {
                    System.out.printf(java.util.Locale.ROOT, "[IA %s %.1f s] %s %s%n", fromVideo ? "video" : "cámara",
                            t, offline ? "(sin ESP32, no se envía)" : "-> ESP32", a.eventJson());
                    controller.runAutomatic(a.eventJson());
                    activated.add(a.eventJson());
                    devices.putAll(ActuatorLog.devicesFor(a.eventJson(), "ia"));
                }
                if (a.message() != null) {
                    String text = offline && a.eventJson() != null ? a.message() + " (ESP32 sin conectar)" : a.message();
                    connection.setMessage(text);
                    messages.add(text);
                }
            }
            if (test) record(json, prob, -1, activated, devices, messages, "Prueba del bloque IA");
            else record(json, prob, t, activated, devices, messages, video != null ? video.getName() : null);
        }));
    }

    /** Arranca el programa de IA si no corre (cada 5 s como mucho); con {@code ping} además lo mantiene vivo. */
    private void keepServerReady(boolean ping) {
        long nowMs = System.currentTimeMillis();
        if (!ensuring && nowMs - lastEnsure > 5000) {
            ensuring = true;
            lastEnsure = nowMs;
            String ip = connection.getCamIp();
            CompletableFuture.runAsync(() -> {
                try {
                    viewer.ensureServer(ip);
                } catch (Exception ignored) {
                    // se reintenta; el error real aparece en la ventana Cámara
                } finally {
                    ensuring = false;
                }
            });
        }
        if (ping && !pinging && nowMs - lastPing > 5000) {
            pinging = true;
            lastPing = nowMs;
            CompletableFuture.runAsync(() -> {
                CameraViewer.fetchStatus();
                pinging = false;
            });
        }
    }

    /** Guarda en el historial lo detectado y lo activado (solo si cambió la escena o se activó/avisó algo). */
    private void record(String json, Map<String, Double> prob, double videoTime, List<String> activated,
                        Map<String, Object> devices, List<String> messages, String video) {
        if (store == null) return;
        Map<String, Object> status;
        try {
            status = Json.parseObject(json);
        } catch (RuntimeException e) {
            status = Map.of();
        }
        String scene = Json.str(status, "escena", "nada");
        if (activated.isEmpty() && messages.isEmpty() && scene.equals(lastScene)) return;
        lastScene = scene;
        Map<String, Object> entry = new LinkedHashMap<>();
        entry.put("video", video);
        if (videoTime >= 0) entry.put("tiempo_video_s", Math.round(videoTime * 10) / 10.0);
        entry.put("escena", scene);
        entry.put("nombre", Json.str(status, "nombre", "Nada"));
        entry.put("confianza", Json.num(status, "confianza", 0));
        entry.put("probabilidades", new LinkedHashMap<>(prob));
        entry.put("origen_video", Json.str(status, "origen", ""));
        entry.put("activado", devices.isEmpty() ? "nada" : ActuatorLog.summary(devices));
        if (!activated.isEmpty()) entry.put("ordenes", activated);
        if (!messages.isEmpty()) entry.put("mensaje", String.join(" | ", messages));
        store.logAi(entry);
    }

    private void leave() {
        if (wasActive) rules.reset();
        wasActive = false;
        lastScene = "";
    }

    /** Segundos desde el último bloque manual de olor (difusores 1 y 2); 0 si hay uno activo ahora. */
    private double manualScentAgo(double t) {
        double best = 1e9;
        for (EffectBlock b : timeline.getBlocks()) {
            EffectType type = b.getType();
            if (type != EffectType.DIFFUSER_1 && type != EffectType.DIFFUSER_2) continue;
            if (t >= b.getStart() && t < b.getEnd()) return 0;
            if (b.getEnd() <= t) best = Math.min(best, t - b.getEnd());
        }
        return best;
    }

    /** Texto de {"error": "..."} (la IA no pudo leer el video) o null. */
    private static String jsonError(String json) {
        if (!json.contains("\"error\"")) return null;
        try {
            return Json.str(Json.parseObject(json), "error", null);
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static Map<String, Double> parse(String json) {
        Map<String, Double> prob = new HashMap<>();
        for (String key : KEYS) {
            Matcher m = Pattern.compile("\"" + key + "\"\\s*:\\s*\\{[^}]*\"p\"\\s*:\\s*([0-9.eE-]+)").matcher(json);
            prob.put(key, m.find() ? Double.parseDouble(m.group(1)) : 0.0);
        }
        return prob;
    }
}
