/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/EffectBlock.java
 * Objetivo:  Modelo de un bloque de efecto en la línea de tiempo: tipo, inicio, duración y valor del parámetro
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import javafx.beans.property.DoubleProperty;
import javafx.beans.property.SimpleDoubleProperty;

/**
 * Modelo de un bloque de efecto colocado en la línea de tiempo.
 * Datos: tipo, inicio, duración (segundos) y valor del parámetro
 * (potencia 0-100 % en ventiladores, ángulo 0-180° en el servo).
 */
public class EffectBlock {

    /** Duración mínima absoluta; cada tipo define la suya en {@link EffectType#getMinDuration()}. */
    public static final double MIN_DURATION = 0.5;

    private final EffectType type;
    private final DoubleProperty start = new SimpleDoubleProperty();
    private final DoubleProperty duration = new SimpleDoubleProperty();
    private final DoubleProperty value = new SimpleDoubleProperty();
    /** Grados que gira el motor paso a paso en la dirección del bloque (0-1200), solo en bloques de ventilador. */
    private final DoubleProperty travel = new SimpleDoubleProperty();

    public EffectBlock(EffectType type, double start, double duration) {
        this.type = type;
        this.start.set(start);
        this.duration.set(duration);
        if (type.hasParam()) value.set(type.getParam().getDefaultValue());
        travel.set(type.movesStepper() ? Math.min(EffectType.STEPPER_DEFAULT_TRAVEL_DEG, getMaxTravel()) : 0);
        // Si el bloque se acorta, el recorrido baja a lo que alcanza a girar en ese tiempo
        this.duration.addListener((o, ov, nv) -> {
            if (travel.get() > getMaxTravel()) travel.set(getMaxTravel());
        });
    }

    public EffectType getType() { return type; }

    public double getStart() { return start.get(); }
    public void setStart(double v) { start.set(v); }
    public DoubleProperty startProperty() { return start; }

    public double getDuration() { return duration.get(); }
    public void setDuration(double v) { duration.set(v); }
    public DoubleProperty durationProperty() { return duration; }

    public double getEnd() { return getStart() + getDuration(); }

    /** Duración mínima de este bloque según su tipo de dispositivo. */
    public double getMinDuration() { return type.getMinDuration(); }

    /** Valor del parámetro (solo tiene sentido si {@code type.hasParam()}). */
    public double getValue() { return value.get(); }
    public void setValue(double v) {
        if (type.hasParam()) {
            v = Math.max(type.getParam().getMin(), Math.min(type.getParam().getMax(), v));
        }
        value.set(v);
    }
    public DoubleProperty valueProperty() { return value; }

    /** Cuánto gira el motor en la dirección del bloque (0 … STEPPER_LIMIT_DEG grados). */
    public double getTravel() { return travel.get(); }
    public void setTravel(double v) {
        double lim = getMaxTravel();
        travel.set(Math.max(0, Math.min(lim, Math.round(Math.abs(v)))));
    }
    public DoubleProperty travelProperty() { return travel; }

    /**
     * Lo más que puede girar el motor en este bloque según su duración
     * (STEPPER_TRAVEL_DEG_PER_S = 100° por segundo de duración, lo pidió Enrick), sin pasar del tope de 1200°.
     */
    public double getMaxTravel() {
        return Math.min(EffectType.STEPPER_LIMIT_DEG,
                Math.floor(getDuration() * EffectType.STEPPER_TRAVEL_DEG_PER_S));
    }

    /** Texto corto del recorrido con su dirección, p. ej. "→ 230°" o "← 230°". */
    public String formatTravel() {
        long t = Math.round(getTravel());
        return (type.stepperSign() < 0 ? "← " : "→ ") + t + "°";
    }

    /** Texto corto del parámetro, p. ej. "75 %" o "120°". Vacío si no tiene. */
    public String formatValue() {
        return type.hasParam() ? type.getParam().format(getValue()) : "";
    }
}
