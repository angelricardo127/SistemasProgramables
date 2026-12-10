/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/Transport.java
 * Objetivo:  Enumerar los medios de comunicación con el ESP32 (Bluetooth o WiFi), igual que COMM_MODE del firmware
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

/** Medio por el que la interfaz habla con el ESP32 (debe coincidir con COMM_MODE en firmware/config.py). */
public enum Transport {
    BLUETOOTH("Bluetooth", "CineSphere", "Nombre Bluetooth del ESP32 (BLE_NAME en config.py)", "bi-broadcast"),
    WIFI("WiFi", "192.168.4.1", "IP del ESP32 (por defecto 192.168.4.1)", "bi-wifi");

    private final String label;
    private final String defaultAddress;
    private final String addressHint;
    private final String connectedIcon;

    Transport(String label, String defaultAddress, String addressHint, String connectedIcon) {
        this.label = label;
        this.defaultAddress = defaultAddress;
        this.addressHint = addressHint;
        this.connectedIcon = connectedIcon;
    }

    public String getLabel() { return label; }
    public String getDefaultAddress() { return defaultAddress; }
    public String getAddressHint() { return addressHint; }
    public String getConnectedIcon() { return connectedIcon; }

    @Override
    public String toString() { return label; }
}
