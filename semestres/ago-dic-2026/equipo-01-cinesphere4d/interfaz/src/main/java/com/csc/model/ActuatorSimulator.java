/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/ActuatorSimulator.java
 * Objetivo:  Calcular sin el ESP32 cómo deberían estar los actuadores en un segundo de la línea de tiempo (mismas reglas que el firmware)
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import java.util.Collection;
import java.util.Comparator;
import java.util.List;

/**
 * Calcula, sin hablar con el ESP32, cómo deberían estar los actuadores en un segundo de la línea de tiempo.
 * Sigue las mismas reglas que el firmware (sequencer.py y hal/stepper.py):
 * <ul>
 *   <li>Motor: cada bloque de ventilador gira su recorrido (0-1200°) en su dirección desde donde esté, sin pasar
 *       las puntas (0° y 1200°), repartiendo el giro en lo que dura el bloque sin pasar la velocidad máxima; si no le
 *       alcanza el tiempo termina después a velocidad máxima (o hasta que empiece el siguiente bloque).
 *       La secuencia empieza con el motor estacionado en la punta izquierda (0°); el recorrido total es 0-1200°.</li>
 *   <li>Ventiladores: encendidos durante el bloque y mientras el motor siga girando por ese bloque.</li>
 *   <li>Servo: ángulo del último bloque de servo que ya empezó (90° si ninguno).</li>
 *   <li>Difusores: encendidos solo durante su bloque.</li>
 * </ul>
 */
public final class ActuatorSimulator {

    public static final double SERVO_REST = 90;

    /** Estado de todos los actuadores en un instante. */
    public record State(double stepperDeg, double stepperTarget, boolean stepperMoving,
                        double fanPower, double servoAngle, boolean[] diffusers) {
        public static State idle() {
            return new State(0, 0, false, 0, SERVO_REST, new boolean[4]);
        }
    }

    private ActuatorSimulator() {}

    /** Estado de la secuencia en el segundo {@code t}, con el motor estacionado en la punta izquierda (0°) al inicio. */
    public static State at(Collection<EffectBlock> blocks, double t) {
        return at(blocks, t, 0, SERVO_REST);
    }

    /**
     * Estado en el segundo {@code t} partiendo con el motor en {@code startDeg} y el servo en {@code startServo}
     * (sirve también para la prueba de un solo bloque, que empieza en 0).
     */
    public static State at(Collection<EffectBlock> blocks, double t, double startDeg, double startServo) {
        List<EffectBlock> fans = blocks.stream()
                .filter(b -> b.getType().movesStepper())
                .sorted(Comparator.comparingDouble(EffectBlock::getStart))
                .toList();
        double pos = startDeg;
        double target = startDeg;
        boolean moving = false;
        double fanPower = 0;
        for (int i = 0; i < fans.size(); i++) {
            EffectBlock b = fans.get(i);
            if (b.getStart() > t) break;
            double next = i + 1 < fans.size() ? fans.get(i + 1).getStart() : Double.POSITIVE_INFINITY;
            Move m = move(b, pos);
            double stopAt = Math.min(b.getStart() + m.time(), next);      // el siguiente bloque lo interrumpe
            double until = Math.min(t, stopAt);
            pos = m.positionAt(until - b.getStart());
            target = m.to();
            boolean stillMoving = t < stopAt && m.distance() > 0;
            if (t < Math.min(b.getEnd(), next) || stillMoving) {
                moving = stillMoving;
                fanPower = b.getValue();
            } else {
                moving = false;
                fanPower = 0;
            }
        }

        double servo = startServo;
        boolean[] diffusers = new boolean[4];
        for (EffectBlock b : blocks) {
            if (b.getStart() > t) continue;
            switch (b.getType()) {
                case SERVO_ROTATE -> {
                    // el último que empezó manda
                    if (latestServoStart(blocks, t) == b.getStart()) servo = b.getValue();
                }
                case DIFFUSER_1, DIFFUSER_2, DIFFUSER_3, DIFFUSER_4 -> {
                    if (t < b.getEnd()) diffusers[b.getType().getLane() - 2] = true;
                }
                default -> { }
            }
        }
        return new State(pos, target, moving, fanPower, servo, diffusers);
    }

    /** Posición del motor justo cuando empieza {@code block} (según los bloques de ventilador anteriores). */
    public static double positionBefore(Collection<EffectBlock> blocks, EffectBlock block) {
        List<EffectBlock> earlier = blocks.stream()
                .filter(b -> b != block && b.getType().movesStepper() && b.getStart() < block.getStart())
                .toList();
        return at(earlier, block.getStart()).stepperDeg();
    }

    /** Movimiento de un bloque desde {@code from}: destino recortado a los topes y a la dirección del bloque. */
    public static Move move(EffectBlock b, double from) {
        double lim = EffectType.STEPPER_LIMIT_DEG;
        int sign = b.getType().stepperSign();
        double dest = Math.max(0, Math.min(lim, from + sign * b.getTravel()));   // 0 = punta izquierda
        if (sign > 0) dest = Math.max(dest, from);       // ya pasado del tope: no regresa
        else if (sign < 0) dest = Math.min(dest, from);
        double distance = Math.abs(dest - from);
        double time = Math.max(b.getDuration(), distance / EffectType.STEPPER_MAX_SPEED_DEG_S);
        return new Move(from, dest, distance, time);
    }

    /** Giro de un bloque: de {@code from} a {@code to} en {@code time} segundos. */
    public record Move(double from, double to, double distance, double time) {
        public double positionAt(double elapsed) {
            if (distance == 0 || time <= 0) return to;
            double f = Math.max(0, Math.min(1, elapsed / time));
            return from + (to - from) * f;
        }
        /** true si el bloque no alcanza a girar todo en su duración (sigue a velocidad máxima). */
        public boolean overruns(double blockDuration) { return time > blockDuration + 1e-6; }
    }

    private static double latestServoStart(Collection<EffectBlock> blocks, double t) {
        double latest = Double.NEGATIVE_INFINITY;
        for (EffectBlock b : blocks) {
            if (b.getType() == EffectType.SERVO_ROTATE && b.getStart() <= t) latest = Math.max(latest, b.getStart());
        }
        return latest;
    }
}
