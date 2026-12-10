/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/ConnectionState.java
 * Objetivo:  Enumerar los estados posibles de la conexión con el ESP32
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

/** Estado de la conexión con el ESP32. */
public enum ConnectionState {
    DISCONNECTED("Desconectado", "bi-wifi-off"),
    CONNECTING("Conectando...", "bi-hourglass-split"),
    CONNECTED("Conectado", "bi-wifi"),
    ERROR("Sin respuesta", "bi-exclamation-circle");

    private final String label;
    private final String iconLiteral;

    ConnectionState(String label, String iconLiteral) {
        this.label = label;
        this.iconLiteral = iconLiteral;
    }

    public String getLabel() { return label; }
    public String getIconLiteral() { return iconLiteral; }
    public String getStyleClass() { return "conn-" + name().toLowerCase(); }
}
