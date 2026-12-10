/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/EffectType.java
 * Objetivo:  Enumerar los tipos de efecto de la línea de tiempo con su carril y su parámetro configurable
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

/**
 * Tipos de efecto que se pueden colocar en la línea de tiempo.
 * Cada tipo pertenece a un carril (lane) y puede tener un parámetro configurable
 * (potencia del ventilador, ángulo del servo...).
 */
public enum EffectType {

    FAN_LEFT_TO_RIGHT("Ventilador izq → der", "Mover ventilador de izquierda a derecha",
            "bi-arrow-right", "effect-fan", 0, "FAN", Param.FAN_POWER, 1.5),
    FAN_RIGHT_TO_LEFT("Ventilador der → izq", "Mover ventilador de derecha a izquierda",
            "bi-arrow-left", "effect-fan", 0, "FAN", Param.FAN_POWER, 1.5),
    SERVO_ROTATE("Girar servo", "Girar el servo de los difusores",
            "bi-arrow-repeat", "effect-servo", 1, "SERVO", Param.SERVO_ANGLE, 1.0),
    DIFFUSER_1("Difusor 1 · Cítrico", "Aroma cítrico (difusor 1)", "bi-droplet-half", "effect-diffuser-1", 2, "DIFFUSER", null, 0.5),
    DIFFUSER_2("Difusor 2 · Mar", "Aroma a mar (difusor 2)", "bi-droplet-half", "effect-diffuser-2", 3, "DIFFUSER", null, 0.5),
    DIFFUSER_3("Difusor 3 · Humo", "Humo / viento (difusor 3)", "bi-droplet-half", "effect-diffuser-3", 4, "DIFFUSER", null, 0.5),
    DIFFUSER_4("Difusor 4 · Humo", "Humo / viento (difusor 4)", "bi-droplet-half", "effect-diffuser-4", 5, "DIFFUSER", null, 0.5),
    /** Mientras dura el bloque, la IA de la cámara activa los efectos sola (ver AiAutomation). No se envía al ESP32. */
    AI_AUTO("IA automática", "La cámara detecta cítricos, mar o humo/viento y activa sola difusores, ventiladores y motor",
            "bi-stars", "effect-ai", 6, "AI", null, 5.0);

    /** Parámetro configurable de un efecto. */
    public enum Param {
        FAN_POWER("Potencia", "%", 0, 100, 100, "bi-speedometer2"),
        SERVO_ANGLE("Ángulo", "°", 0, 180, 90, "bi-compass");

        private final String label;
        private final String unit;
        private final double min;
        private final double max;
        private final double defaultValue;
        private final String iconLiteral;

        Param(String label, String unit, double min, double max, double defaultValue, String iconLiteral) {
            this.label = label;
            this.unit = unit;
            this.min = min;
            this.max = max;
            this.defaultValue = defaultValue;
            this.iconLiteral = iconLiteral;
        }

        public String getLabel() { return label; }
        public String getUnit() { return unit; }
        public double getMin() { return min; }
        public double getMax() { return max; }
        public double getDefaultValue() { return defaultValue; }
        public String getIconLiteral() { return iconLiteral; }

        public String format(double value) {
            return Math.round(value) + ("%".equals(unit) ? " %" : unit);
        }
    }

    /** Nombre, icono y estilo de cada carril de la línea de tiempo. */
    public static final String[] LANE_NAMES = {"Ventilador", "Servo difusores", "Cítrico (D1)", "Mar (D2)", "Humo (D3)", "Humo (D4)", "IA automática"};
    public static final String[] LANE_ICONS = {"bi-wind", "bi-arrow-repeat", "bi-droplet", "bi-droplet", "bi-droplet", "bi-droplet", "bi-stars"};
    public static final String[] LANE_STYLES = {"effect-fan", "effect-servo", "effect-diffuser-1", "effect-diffuser-2", "effect-diffuser-3", "effect-diffuser-4", "effect-ai"};

    private final String label;
    private final String description;
    private final String iconLiteral;
    private final String styleClass;
    private final int lane;
    private final String device;
    private final Param param;
    private final double minDuration;

    EffectType(String label, String description, String iconLiteral, String styleClass,
               int lane, String device, Param param, double minDuration) {
        this.label = label;
        this.description = description;
        this.iconLiteral = iconLiteral;
        this.styleClass = styleClass;
        this.lane = lane;
        this.device = device;
        this.param = param;
        this.minDuration = minDuration;
    }

    public String getLabel() { return label; }
    public String getDescription() { return description; }
    public String getIconLiteral() { return iconLiteral; }
    public String getStyleClass() { return styleClass; }
    public int getLane() { return lane; }
    /** Dispositivo del ESP32 al que corresponde: FAN, SERVO o DIFFUSER. */
    public String getDevice() { return device; }
    /** Parámetro configurable, o {@code null} si el efecto no tiene. */
    public Param getParam() { return param; }
    public boolean hasParam() { return param != null; }
    /** true para el bloque de IA automática: lo maneja la interfaz, no se manda al ESP32. */
    public boolean isAutomatic() { return "AI".equals(device); }
    /**
     * Duración mínima realista (s), según el tiempo de reacción del dispositivo:
     * difusores 0.5 s, servo 1 s y ventiladores 1.5 s.
     */
    public double getMinDuration() { return minDuration; }

    public static int laneCount() { return LANE_NAMES.length; }

    /** Tope de seguridad del motor paso a paso a cada lado del centro (igual que STEPPER_MAX_SIDE_DEG del ESP32). */
    public static final double STEPPER_LIMIT_DEG = 1200;
    /** Recorrido por defecto de un bloque de ventilador nuevo (grados en su dirección). */
    public static final double STEPPER_DEFAULT_TRAVEL_DEG = 230;
    /** Velocidad máxima del motor en grados por segundo, con margen (medida en la placa: 460° en ~2.0-2.3 s). */
    public static final double STEPPER_MAX_SPEED_DEG_S = 200;
    /** Recorrido permitido por cada segundo que dura un bloque de ventilador (100° por segundo, lo eligió Enrick). */
    public static final double STEPPER_TRAVEL_DEG_PER_S = 100;

    /** true para los bloques que mueven el motor paso a paso (ventilador izq → der / der → izq). */
    public boolean movesStepper() { return this == FAN_LEFT_TO_RIGHT || this == FAN_RIGHT_TO_LEFT; }
    /** +1 si gira hacia la derecha (izq → der), -1 hacia la izquierda, 0 si no mueve el motor. */
    public int stepperSign() { return this == FAN_LEFT_TO_RIGHT ? 1 : this == FAN_RIGHT_TO_LEFT ? -1 : 0; }

}
