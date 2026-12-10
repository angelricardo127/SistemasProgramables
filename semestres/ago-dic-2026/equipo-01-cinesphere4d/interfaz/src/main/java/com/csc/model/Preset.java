/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/Preset.java
 * Objetivo:  Modelo de un preset (línea de tiempo guardada, suelta o asociada a un video) y su conversión a JSON
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import java.io.File;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Una línea de tiempo guardada (preset). Puede ir asociada a un video (se carga sola al abrir ese video)
 * o ser suelta (se elige de la lista). Se guarda en la PC y, si está configurado, en Firebase.
 *
 * <pre>
 * {"id":"video_trailer_mp4_1048576", "nombre":"Tráiler", "duracion":60.0, "actualizado":1764380000000,
 *  "video":{"clave":"trailer_mp4_1048576","nombre":"trailer.mp4"},          (o sin "video")
 *  "bloques":[{"tipo":"FAN_LEFT_TO_RIGHT","inicio":1.0,"duracion":2.0,"valor":75,"recorrido":230}, ...]}
 * </pre>
 */
public class Preset {

    /** Un bloque guardado (copia sin JavaFX de {@link EffectBlock}). */
    public record Block(EffectType type, double start, double duration, double value, double travel) { }

    private final String id;
    private final String name;
    private final String videoKey;      // null = preset sin video
    private final String videoName;
    private final double duration;
    private final List<Block> blocks;
    private final long updated;
    /** Dónde está: "PC", "Nube" o "PC y nube" (solo para mostrarlo; no se guarda). */
    private String location = "PC";

    public Preset(String id, String name, String videoKey, String videoName, double duration,
                  List<Block> blocks, long updated) {
        this.id = id;
        this.name = name;
        this.videoKey = videoKey;
        this.videoName = videoName;
        this.duration = duration;
        this.blocks = List.copyOf(blocks);
        this.updated = updated;
    }

    // ------------------------------------------------------------------ crear / aplicar

    /** Copia la línea de tiempo actual. {@code video} puede ser null (preset sin video). */
    public static Preset fromTimeline(TimelineModel model, String name, File video) {
        List<Block> list = new ArrayList<>();
        for (EffectBlock b : model.getBlocks()) {
            list.add(new Block(b.getType(), b.getStart(), b.getDuration(), b.getValue(), b.getTravel()));
        }
        String key = video == null ? null : videoKey(video);
        String id = key != null ? "video_" + key : "p_" + safeKey(name);
        return new Preset(id, name, key, video == null ? null : video.getName(),
                model.getTotalDuration(), list, System.currentTimeMillis());
    }

    /**
     * Reemplaza los bloques de la línea de tiempo por los del preset.
     * @param keepDuration true si hay un video abierto: se queda la duración del video
     */
    public void applyTo(TimelineModel model, boolean keepDuration) {
        List<EffectBlock> list = new ArrayList<>();
        for (Block b : blocks) {
            EffectBlock eb = new EffectBlock(b.type(), b.start(), b.duration());
            if (b.type().hasParam()) eb.setValue(b.value());
            if (b.type().movesStepper()) eb.setTravel(b.travel());
            list.add(eb);
        }
        model.replaceBlocks(list, keepDuration ? -1 : duration);
    }

    /**
     * Clave de un video para Firebase: nombre del archivo + tamaño en bytes (así un video con el mismo nombre
     * pero distinto contenido no usa el preset equivocado). Solo letras, números, _ y -.
     */
    public static String videoKey(File video) {
        return safeKey(video.getName()) + "_" + video.length();
    }

    /** Texto válido como clave de Firebase (sin . $ # [ ] / ni acentos). */
    public static String safeKey(String text) {
        String plain = Normalizer.normalize(text == null ? "" : text.trim(), Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "");
        String key = plain.replaceAll("[^A-Za-z0-9_-]+", "_").replaceAll("^_+|_+$", "");
        if (key.length() > 80) key = key.substring(0, 80);
        return key.isEmpty() ? "sin_nombre" : key.toLowerCase(Locale.ROOT);
    }

    // ------------------------------------------------------------------ JSON

    public Map<String, Object> toMap() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", id);
        m.put("nombre", name);
        m.put("duracion", duration);
        m.put("actualizado", updated);
        if (videoKey != null) {
            Map<String, Object> v = new LinkedHashMap<>();
            v.put("clave", videoKey);
            v.put("nombre", videoName);
            m.put("video", v);
        }
        List<Object> list = new ArrayList<>();
        for (Block b : blocks) {
            Map<String, Object> bm = new LinkedHashMap<>();
            bm.put("tipo", b.type().name());
            bm.put("inicio", round(b.start()));
            bm.put("duracion", round(b.duration()));
            if (b.type().hasParam()) bm.put("valor", Math.round(b.value()));
            if (b.type().movesStepper()) bm.put("recorrido", Math.round(b.travel()));
            list.add(bm);
        }
        m.put("bloques", list);
        return m;
    }

    /** Lee un preset guardado; devuelve null si no tiene lo mínimo. Ignora bloques de tipos desconocidos. */
    @SuppressWarnings("unchecked")
    public static Preset fromMap(String fallbackId, Map<String, Object> m) {
        if (m == null) return null;
        String id = m.get("id") instanceof String s ? s : fallbackId;
        String name = m.get("nombre") instanceof String s ? s : id;
        double duration = m.get("duracion") instanceof Number n ? n.doubleValue() : TimelineModel.DEFAULT_DURATION;
        long updated = m.get("actualizado") instanceof Number n ? n.longValue() : 0;
        String key = null;
        String videoName = null;
        if (m.get("video") instanceof Map<?, ?> v) {
            key = v.get("clave") instanceof String s ? s : null;
            videoName = v.get("nombre") instanceof String s ? s : null;
        }
        List<Block> list = new ArrayList<>();
        // Firebase devuelve las listas como lista, o como objeto {"0":..,"1":..} si tienen huecos
        Iterable<Object> raw = m.get("bloques") instanceof List<?> l ? (List<Object>) l
                : m.get("bloques") instanceof Map<?, ?> mm ? ((Map<String, Object>) mm).values() : List.of();
        for (Object o : raw) {
            if (!(o instanceof Map<?, ?> bm)) continue;
            try {
                EffectType type = EffectType.valueOf(String.valueOf(bm.get("tipo")));
                double start = ((Number) bm.get("inicio")).doubleValue();
                double dur = ((Number) bm.get("duracion")).doubleValue();
                double value = bm.get("valor") instanceof Number n ? n.doubleValue()
                        : type.hasParam() ? type.getParam().getDefaultValue() : 0;
                // "recorrido": grados que gira el motor; los presets viejos no lo tienen
                double travel = bm.get("recorrido") instanceof Number n ? n.doubleValue()
                        : EffectType.STEPPER_DEFAULT_TRAVEL_DEG;
                list.add(new Block(type, start, dur, value, travel));
            } catch (RuntimeException ignored) {
                // bloque de una versión distinta de la interfaz: se salta
            }
        }
        return id == null ? null : new Preset(id, name, key, videoName, duration, list, updated);
    }

    private static double round(double v) {
        return Math.round(v * 1000) / 1000.0;
    }

    // ------------------------------------------------------------------ datos

    public String getId() { return id; }
    public String getName() { return name; }
    public String getVideoKey() { return videoKey; }
    public String getVideoName() { return videoName; }
    public boolean hasVideo() { return videoKey != null; }
    public double getDuration() { return duration; }
    public List<Block> getBlocks() { return blocks; }
    public long getUpdated() { return updated; }
    public String getLocation() { return location; }
    public void setLocation(String location) { this.location = location; }
}
