/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/AiRules.java
 * Objetivo:  Reglas de la IA automática: decidir qué efecto encender según las probabilidades (olores máx. 5 s y 90 s entre olores)
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Reglas de la IA automática (bloque "IA automática" de la línea de tiempo). Sin JavaFX ni red: recibe
 * las probabilidades de la IA y el reloj, y decide qué encender. Así se puede probar sola.
 *
 * <ul>
 *   <li>Cítrico → difusor 1, mar → difusor 2. Son OLORES: duran máximo {@link #SCENT_SECONDS} s y entre un olor
 *       y otro deben pasar al menos {@link #SCENT_GAP_SECONDS} s (también respecto a los bloques manuales de los
 *       difusores 1 y 2), para que no se mezclen.</li>
 *   <li>Humo / viento → difusores 3 y 4 + ventiladores con el motor paso a paso, sin restricción
 *       (se renuevan mientras siga detectándose, alternando la dirección).</li>
 *   <li>Una escena cuenta como detectada si su probabilidad pasa {@link #THRESHOLD} en {@link #CONFIRM}
 *       lecturas seguidas. Puede haber varias a la vez.</li>
 * </ul>
 */
public class AiRules {

    public static final double THRESHOLD = 0.45;
    public static final int CONFIRM = 2;
    public static final double SCENT_SECONDS = 5.0;
    public static final double SCENT_GAP_SECONDS = 90.0;
    public static final double SMOKE_SECONDS = 5.0;
    public static final int FAN_POWER = 100;

    /** Una orden para el ESP32 (se manda como evento de prueba) y el texto para la barra de estado. */
    public record Action(String eventJson, String message) { }

    private int citrusStreak;
    private int seaStreak;
    private int smokeStreak;
    /** Segundo (reloj de la PC) en que terminó el último olor; muy negativo = nunca. */
    private double lastScentEnd = -1e9;
    private double smokeUntil = -1e9;
    private boolean fanLeftToRight = true;
    private String lastNotice = "";
    /** false = sin la espera de {@link #SCENT_GAP_SECONDS} s entre olores (botón "Probar" del bloque IA). */
    private boolean scentGap;

    public AiRules() { this(true); }

    public AiRules(boolean scentGap) { this.scentGap = scentGap; }

    /** Activa o quita la espera de {@link #SCENT_GAP_SECONDS} s entre olores. */
    public void setScentGap(boolean scentGap) { this.scentGap = scentGap; }

    /** Olvida todo (al detener o al salir del bloque). */
    public void reset() {
        citrusStreak = seaStreak = smokeStreak = 0;
        smokeUntil = -1e9;
    }

    /**
     * @param prob          probabilidad de cada escena (claves "citrico", "mar", "humo_viento")
     * @param now           reloj en segundos (System.nanoTime() / 1e9)
     * @param manualScentAgo segundos desde que terminó (o 0 si está activo) el último bloque manual de difusor 1 o 2
     *                       en la línea de tiempo, o un número grande si no hay
     * @return órdenes a mandar ahora (puede estar vacía)
     */
    public List<Action> update(Map<String, Double> prob, double now, double manualScentAgo) {
        citrusStreak = streak(prob, "citrico", citrusStreak);
        seaStreak = streak(prob, "mar", seaStreak);
        smokeStreak = streak(prob, "humo_viento", smokeStreak);
        List<Action> actions = new ArrayList<>();

        // ---- Humo / viento: sin restricción, se renueva al terminar el anterior
        if (smokeStreak >= CONFIRM && now >= smokeUntil - 0.5) {
            String dir = fanLeftToRight ? "LTR" : "RTL";
            fanLeftToRight = !fanLeftToRight;
            actions.add(new Action(diffuser(3, SMOKE_SECONDS), null));
            actions.add(new Action(diffuser(4, SMOKE_SECONDS), null));
            actions.add(new Action(String.format(java.util.Locale.ROOT,
                    "{\"device\":\"FAN\",\"dir\":\"%s\",\"start\":0,\"end\":%.1f,\"value\":%d,\"deg\":%d}",
                    dir, SMOKE_SECONDS, FAN_POWER, Math.round(Math.min(EffectType.STEPPER_LIMIT_DEG,
                            SMOKE_SECONDS * EffectType.STEPPER_TRAVEL_DEG_PER_S))),
                    "IA: humo/viento → difusores 3 y 4 + ventiladores y motor"));
            smokeUntil = now + SMOKE_SECONDS;
        }

        // ---- Olores: uno a la vez y con pausa para que no se mezclen
        String scent = null;
        int id = 0;
        if (citrusStreak >= CONFIRM && (seaStreak < CONFIRM || prob.getOrDefault("citrico", 0.0) >= prob.getOrDefault("mar", 0.0))) {
            scent = "cítrico";
            id = 1;
        } else if (seaStreak >= CONFIRM) {
            scent = "mar";
            id = 2;
        }
        if (scent != null) {
            double sinceAi = now - lastScentEnd;
            double wait = scentGap
                    ? Math.max(SCENT_GAP_SECONDS - sinceAi, SCENT_GAP_SECONDS - manualScentAgo)
                    : now - lastScentEnd < 0 ? lastScentEnd - now : 0;   // sin espera: solo no encima del olor en curso
            if (wait <= 0) {
                actions.add(new Action(diffuser(id, SCENT_SECONDS),
                        "IA: " + scent + " → difusor " + id + " (" + (int) SCENT_SECONDS + " s)"));
                lastScentEnd = now + SCENT_SECONDS;
                lastNotice = "";
            } else if (scentGap) {
                String notice = "IA: " + scent + " detectado, espera " + (int) Math.ceil(wait)
                        + " s para no mezclar olores";
                if (!notice.equals(lastNotice)) {
                    actions.add(new Action(null, notice));
                    lastNotice = notice;
                }
            }
        }
        return actions;
    }

    /**
     * Revisa los bloques manuales de olor (difusores 1 y 2) de la línea de tiempo: avisa si alguno dura más de
     * 5 s o si dos olores quedan a menos de 90 s. Devuelve null si todo está bien.
     */
    public static String checkManualScents(java.util.Collection<EffectBlock> blocks) {
        List<EffectBlock> scents = blocks.stream()
                .filter(b -> b.getType() == EffectType.DIFFUSER_1 || b.getType() == EffectType.DIFFUSER_2)
                .sorted(java.util.Comparator.comparingDouble(EffectBlock::getStart))
                .toList();
        for (EffectBlock b : scents) {
            if (b.getDuration() > SCENT_SECONDS + 1e-6) {
                return String.format(java.util.Locale.ROOT, "Ojo: el %s en %.1f s dura %.1f s (los olores máx. %.0f s)",
                        b.getType().getLabel(), b.getStart(), b.getDuration(), SCENT_SECONDS);
            }
        }
        for (int i = 1; i < scents.size(); i++) {
            double gap = scents.get(i).getStart() - scents.get(i - 1).getEnd();
            if (gap < SCENT_GAP_SECONDS) {
                return String.format(java.util.Locale.ROOT, "Ojo: dos olores a solo %.0f s (en %.1f s); deja %.0f s para que no se mezclen",
                        Math.max(0, gap), scents.get(i).getStart(), SCENT_GAP_SECONDS);
            }
        }
        return null;
    }

    private static int streak(Map<String, Double> prob, String key, int current) {
        return prob.getOrDefault(key, 0.0) >= THRESHOLD ? current + 1 : 0;
    }

    private static String diffuser(int id, double seconds) {
        return String.format(java.util.Locale.ROOT,
                "{\"device\":\"DIFFUSER\",\"id\":%d,\"start\":0,\"end\":%.1f}", id, seconds);
    }
}
