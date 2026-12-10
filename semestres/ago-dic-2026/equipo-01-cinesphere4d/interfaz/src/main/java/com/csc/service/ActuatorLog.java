/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/ActuatorLog.java
 * Objetivo:  Traducir las órdenes enviadas al ESP32 al estado de cada actuador que se guarda en Firebase
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Traduce las órdenes que se mandan al ESP32 (JSON de {@link SequenceSerializer}) al estado de cada actuador
 * que se guarda en Firebase ({@code estado_actual/actuadores}): humidificadores 1-4, ventiladores, motor y servo.
 */
public final class ActuatorLog {

    public static final String[] DEVICES = {"humidificador_1", "humidificador_2", "humidificador_3", "humidificador_4",
            "ventiladores", "motor", "servo"};

    private ActuatorLog() {}

    /** Estado de los actuadores que enciende un evento suelto ("test" o de la IA), que dura {@code end - start} s. */
    public static Map<String, Object> devicesFor(String eventJson, String source) {
        Map<String, Object> states = new LinkedHashMap<>();
        Map<String, Object> ev;
        try {
            ev = Json.parseObject(eventJson);
        } catch (RuntimeException e) {
            return states;
        }
        long now = System.currentTimeMillis();
        double seconds = Json.num(ev, "end", 0) - Json.num(ev, "start", 0);
        long until = now + Math.round(seconds * 1000);
        switch (Json.str(ev, "device", "")) {
            case "DIFFUSER" -> states.put("humidificador_" + (int) Json.num(ev, "id", 0), on(now, until, source, null));
            case "FAN" -> {
                // El bloque de ventilador también gira el motor paso a paso en la dirección indicada
                Map<String, Object> fans = on(now, until, source, Json.num(ev, "value", 100));
                fans.put("unidad", "%");
                states.put("ventiladores", fans);
                Map<String, Object> motor = on(now, until, source, null);
                motor.put("direccion", "RTL".equals(Json.str(ev, "dir", "LTR")) ? "der_a_izq" : "izq_a_der");
                states.put("motor", motor);
            }
            case "SERVO" -> {
                Map<String, Object> servo = on(now, until, source, Json.num(ev, "value", 90));
                servo.put("unidad", "grados");
                states.put("servo", servo);
            }
            default -> { }
        }
        return states;
    }

    /** Todo apagado (botón Detener). */
    public static Map<String, Object> allOff(String source) {
        Map<String, Object> states = new LinkedHashMap<>();
        long now = System.currentTimeMillis();
        for (String d : DEVICES) {
            Map<String, Object> s = new LinkedHashMap<>();
            s.put("activo", false);
            s.put("desde", now);
            s.put("origen", source);
            states.put(d, s);
        }
        return states;
    }

    /** Nombres legibles de lo que se encendió, p. ej. "humidificador_3" o "ventiladores + motor". */
    public static String summary(Map<String, Object> states) {
        return String.join(" + ", states.keySet());
    }

    private static Map<String, Object> on(long now, long until, String source, Double value) {
        Map<String, Object> s = new LinkedHashMap<>();
        s.put("activo", true);
        s.put("desde", now);
        s.put("hasta", until);
        s.put("origen", source);
        if (value != null) s.put("valor", value);
        return s;
    }
}
