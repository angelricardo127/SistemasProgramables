/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/CloudStore.java
 * Objetivo:  Guardar presets, historial de la IA y eventos de los actuadores en la PC y, si está configurado, en Firebase
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import com.csc.model.Preset;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Guardado de la interfaz: presets de la línea de tiempo, historial de la IA automática y eventos
 * de los actuadores.
 *
 * <ul>
 *   <li>Siempre se guarda en la PC, en {@code %USERPROFILE%\.cinesphere\} (respaldo, funciona sin internet).</li>
 *   <li>Si Firebase está configurado ({@link FirebaseClient}), también se sube. Los presets que solo están en la PC
 *       (p. ej. guardados sin internet) se suben solos la próxima vez que se abre la lista.</li>
 * </ul>
 * Todo corre en un hilo aparte; los métodos devuelven {@link CompletableFuture}.
 * Rutas en Firebase: ver {@code firebase/esquema.md}.
 */
public class CloudStore {

    private static final DateTimeFormatter SESSION = DateTimeFormatter.ofPattern("yyyy-MM-dd_HH-mm-ss");
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("yyyy-MM-dd");
    private static final DateTimeFormatter STAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    private final FirebaseClient firebase;
    private final Path home;
    private final Path presetDir;
    private final Path historyFile;
    private final Path eventsFile;
    /** Sesión de la interfaz (cada vez que se abre): agrupa el historial de la IA. */
    private final String session = LocalDateTime.now().format(SESSION);
    private final ExecutorService worker = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "cinesphere-guardado");
        t.setDaemon(true);
        return t;
    });
    private volatile String lastCloudError;

    public CloudStore() {
        this(new FirebaseClient(), Path.of(System.getProperty("user.home"), ".cinesphere"));
    }

    public CloudStore(FirebaseClient firebase, Path home) {
        this.firebase = firebase;
        this.home = home;
        this.presetDir = home.resolve("presets");
        this.historyFile = home.resolve("historial_ia").resolve(session + ".jsonl");
        this.eventsFile = home.resolve("eventos").resolve(LocalDateTime.now().format(DAY) + ".jsonl");
    }

    public boolean cloudEnabled() { return firebase.isConfigured(); }

    /** Estado del guardado para mostrarlo: nube en uso o solo PC, y el último error de la nube. */
    public String describe() {
        String base = firebase.isConfigured() ? firebase.describe() : "Solo en la PC - " + firebase.describe();
        return lastCloudError != null ? base + " (último error: " + lastCloudError + ")" : base;
    }

    public Path localFolder() { return home; }

    /** Termina lo pendiente (máx. 3 s) al cerrar la interfaz. */
    public void shutdown() {
        worker.shutdown();
        try {
            worker.awaitTermination(3, java.util.concurrent.TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    /**
     * Prueba la nube: escribe y lee {@code prueba/conexion}. Termina con el texto a mostrar;
     * falla (excepcionalmente) si no hay configuración o no hay internet.
     */
    public CompletableFuture<String> testConnection() {
        return CompletableFuture.supplyAsync(() -> {
            if (!firebase.isConfigured()) throw new IllegalStateException(firebase.describe());
            try {
                long t0 = System.currentTimeMillis();
                Map<String, Object> probe = new LinkedHashMap<>();
                probe.put("t", t0);
                probe.put("fecha", LocalDateTime.now().format(STAMP));
                probe.put("desde", "interfaz");
                firebase.put("prueba/conexion", probe);
                firebase.get("prueba/conexion");
                lastCloudError = null;
                return "Firebase conectado: " + firebase.describe().replaceFirst("^Firebase: ", "")
                        .replaceFirst("-default-rtdb[.].*$", "") + " (" + (System.currentTimeMillis() - t0) + " ms)";
            } catch (Exception e) {
                lastCloudError = e.getMessage();
                throw new IllegalStateException(e.getMessage() == null ? e.toString() : e.getMessage(), e);
            }
        }, worker);
    }

    // ------------------------------------------------------------------ presets

    /** Guarda en la PC y, si se puede, en Firebase. Termina con el texto para la barra de estado. */
    public CompletableFuture<String> savePreset(Preset preset) {
        return CompletableFuture.supplyAsync(() -> {
            try {
                writeLocal(preset);
            } catch (IOException e) {
                throw new RuntimeException("no se pudo guardar en la PC: " + e.getMessage(), e);
            }
            String where = "en la PC";
            if (firebase.isConfigured()) {
                where = cloud(() -> firebase.put("presets/" + preset.getId(), preset.toMap()))
                        ? "en la PC y en Firebase" : "en la PC (Firebase falló: " + lastCloudError + ")";
            }
            return "Preset \"" + preset.getName() + "\" guardado " + where;
        }, worker);
    }

    /** Todos los presets (PC + nube, el más reciente de cada uno), ordenados: primero los más nuevos. */
    public CompletableFuture<List<Preset>> listPresets() {
        return CompletableFuture.supplyAsync(() -> {
            Map<String, Preset> local = readLocal();
            Map<String, Preset> remote = firebase.isConfigured() ? readRemote() : Map.of();
            Map<String, Preset> all = new LinkedHashMap<>();
            for (Preset p : local.values()) {
                Preset r = remote.get(p.getId());
                if (r == null) {
                    p.setLocation("PC");
                    if (remote != REMOTE_FAILED && firebase.isConfigured()) {
                        if (cloud(() -> firebase.put("presets/" + p.getId(), p.toMap()))) p.setLocation("PC y nube");
                    }
                    all.put(p.getId(), p);
                } else if (r.getUpdated() > p.getUpdated()) {
                    r.setLocation("PC y nube");
                    tryWriteLocal(r);                                // la nube es más nueva: actualiza la copia
                    all.put(r.getId(), r);
                } else {
                    if (r.getUpdated() < p.getUpdated()) cloud(() -> firebase.put("presets/" + p.getId(), p.toMap()));
                    p.setLocation("PC y nube");
                    all.put(p.getId(), p);
                }
            }
            for (Preset r : remote.values()) {
                if (all.containsKey(r.getId())) continue;
                r.setLocation("Nube");
                tryWriteLocal(r);                                    // copia de respaldo en esta PC
                all.put(r.getId(), r);
            }
            List<Preset> list = new ArrayList<>(all.values());
            list.sort(Comparator.comparingLong(Preset::getUpdated).reversed());
            return list;
        }, worker);
    }

    /** Preset asociado a un video (o null). Busca primero en la PC y luego en la nube. */
    public CompletableFuture<Preset> findForVideo(String videoKey) {
        return CompletableFuture.supplyAsync(() -> {
            String id = "video_" + videoKey;
            Preset local = readLocal().get(id);
            Preset remote = null;
            if (firebase.isConfigured()) {
                try {
                    remote = Preset.fromMap(id, Json.parseObject(firebase.get("presets/" + id)));
                    if (remote != null && remote.getBlocks().isEmpty() && remote.getUpdated() == 0) remote = null;
                } catch (Exception e) {
                    lastCloudError = e.getMessage();
                }
            }
            if (remote != null && (local == null || remote.getUpdated() > local.getUpdated())) {
                tryWriteLocal(remote);
                return remote;
            }
            return local;
        }, worker);
    }

    public CompletableFuture<String> deletePreset(Preset preset) {
        return CompletableFuture.supplyAsync(() -> {
            try {
                Files.deleteIfExists(presetFile(preset.getId()));
            } catch (IOException e) {
                throw new RuntimeException("no se pudo borrar de la PC: " + e.getMessage(), e);
            }
            boolean cloudOk = !firebase.isConfigured() || cloud(() -> firebase.delete("presets/" + preset.getId()));
            return "Preset \"" + preset.getName() + "\" borrado" + (cloudOk ? "" : " de la PC (Firebase falló)");
        }, worker);
    }

    private void writeLocal(Preset p) throws IOException {
        Files.createDirectories(presetDir);
        Files.writeString(presetFile(p.getId()), Json.write(p.toMap()), StandardCharsets.UTF_8);
    }

    private void tryWriteLocal(Preset p) {
        try {
            writeLocal(p);
        } catch (IOException ignored) {
            // solo era la copia de respaldo
        }
    }

    private Path presetFile(String id) {
        return presetDir.resolve(Preset.safeKey(id) + ".json");
    }

    private Map<String, Preset> readLocal() {
        Map<String, Preset> map = new LinkedHashMap<>();
        if (!Files.isDirectory(presetDir)) return map;
        try (DirectoryStream<Path> files = Files.newDirectoryStream(presetDir, "*.json")) {
            for (Path f : files) {
                try {
                    String name = f.getFileName().toString().replaceFirst("\\.json$", "");
                    Preset p = Preset.fromMap(name, Json.parseObject(Files.readString(f, StandardCharsets.UTF_8)));
                    if (p != null) map.put(p.getId(), p);
                } catch (Exception ignored) {
                    // archivo dañado: se salta
                }
            }
        } catch (IOException ignored) {
            // carpeta inaccesible
        }
        return map;
    }

    /** Marca "la nube no respondió" (distinto de "la nube no tiene nada"). */
    private static final Map<String, Preset> REMOTE_FAILED = new LinkedHashMap<>();

    private Map<String, Preset> readRemote() {
        try {
            Map<String, Object> all = Json.parseObject(firebase.get("presets"));
            Map<String, Preset> map = new LinkedHashMap<>();
            for (Map.Entry<String, Object> e : all.entrySet()) {
                @SuppressWarnings("unchecked")
                Map<String, Object> m = e.getValue() instanceof Map ? (Map<String, Object>) e.getValue() : null;
                Preset p = Preset.fromMap(e.getKey(), m);
                if (p != null) map.put(p.getId(), p);
            }
            lastCloudError = null;
            return map;
        } catch (Exception e) {
            lastCloudError = e.getMessage();
            return REMOTE_FAILED;
        }
    }

    // ------------------------------------------------------------------ historial de la IA y eventos

    /**
     * Una entrada del historial de la IA automática: lo que detectó y lo que activó.
     * Se agregan fecha y sesión; en Firebase va a {@code historial_ia/<sesión>/<clave automática>}.
     */
    public void logAi(Map<String, Object> entry) {
        Map<String, Object> e = stamped(entry);
        worker.execute(() -> {
            appendLine(historyFile, e);
            if (firebase.isConfigured()) cloud(() -> firebase.push("historial_ia/" + session, e));
        });
    }

    /**
     * Evento de los actuadores (secuencia enviada, prueba, IA, detener...). Va a {@code eventos/<día>/<clave>};
     * si trae "dispositivos", además se actualiza {@code estado_actual/actuadores/<dispositivo>}.
     */
    public void logEvent(Map<String, Object> event, Map<String, Object> deviceStates) {
        Map<String, Object> e = stamped(event);
        worker.execute(() -> {
            appendLine(eventsFile, e);
            if (!firebase.isConfigured()) return;
            cloud(() -> firebase.push("eventos/" + LocalDateTime.now().format(DAY), e));
            if (deviceStates != null && !deviceStates.isEmpty()) {
                cloud(() -> firebase.patch("estado_actual/actuadores", deviceStates));
            }
        });
    }

    public String getSession() { return session; }

    private Map<String, Object> stamped(Map<String, Object> entry) {
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("t", System.currentTimeMillis());
        e.put("fecha", LocalDateTime.now().format(STAMP));
        e.put("sesion", session);
        e.putAll(entry);
        return e;
    }

    private static void appendLine(Path file, Map<String, Object> e) {
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file, Json.write(e) + "\n", StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) {
            // el historial local es de respaldo
        }
    }

    private interface CloudCall { void run() throws Exception; }

    /** Ejecuta una llamada a Firebase; guarda el error para mostrarlo y devuelve si funcionó. */
    private boolean cloud(CloudCall call) {
        try {
            call.run();
            lastCloudError = null;
            return true;
        } catch (Exception e) {
            lastCloudError = e.getMessage();
            return false;
        }
    }
}
