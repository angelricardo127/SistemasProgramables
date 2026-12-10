/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/BluetoothCheck.java
 * Objetivo:  Prueba rápida por consola del enlace Bluetooth con el ESP32 (PIN, estado y cada actuador) sin abrir la interfaz
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

/**
 * Prueba rápida del enlace Bluetooth con el ESP32, sin abrir la interfaz.
 * Conecta, envía el PIN, pide el estado, prueba cada actuador unos segundos y lo detiene todo.
 *
 * Uso: java com.csc.service.BluetoothCheck [nombre] [pin]
 */
public final class BluetoothCheck {

    private BluetoothCheck() { }

    public static void main(String[] args) throws Exception {
        String name = args.length > 0 ? args[0] : BluetoothEsp32Client.DEFAULT_NAME;
        String pin = args.length > 1 ? args[1] : "4321";
        BluetoothEsp32Client esp = new BluetoothEsp32Client(name, pin);
        try {
            System.out.println("Conectar: " + esp.connect().get());
            String[] tests = {
                "{\"device\":\"SERVO\",\"start\":0,\"end\":2,\"value\":30}",
                "{\"device\":\"SERVO\",\"start\":0,\"end\":2,\"value\":150}",
                "{\"device\":\"DIFFUSER\",\"id\":1,\"start\":0,\"end\":2}",
                "{\"device\":\"DIFFUSER\",\"id\":2,\"start\":0,\"end\":2}",
                "{\"device\":\"DIFFUSER\",\"id\":3,\"start\":0,\"end\":2}",
                "{\"device\":\"DIFFUSER\",\"id\":4,\"start\":0,\"end\":2}",
                "{\"device\":\"FAN\",\"dir\":\"LTR\",\"start\":0,\"end\":3,\"value\":60}",
                "{\"device\":\"FAN\",\"dir\":\"RTL\",\"start\":0,\"end\":3,\"value\":100}",
            };
            for (String t : tests) {
                System.out.println("Prueba " + t + " -> " + esp.test(t).get());
                Thread.sleep(2500);
                System.out.println("Estado: " + esp.status().get());
            }
            String seq = "{\"duration\":4,\"events\":[{\"device\":\"DIFFUSER\",\"id\":1,\"start\":0,\"end\":2},"
                    + "{\"device\":\"SERVO\",\"start\":1,\"end\":3,\"value\":45}]}";
            System.out.println("Secuencia: " + esp.uploadSequence(seq).get());
            System.out.println("Play: " + esp.play(0).get());
            Thread.sleep(1500);
            System.out.println("Estado: " + esp.status().get());
            System.out.println("Stop: " + esp.stop().get());
            System.out.println("RESULTADO: OK");
        } catch (Exception e) {
            System.out.println("RESULTADO: FALLÓ -> " + e);
        } finally {
            esp.close();
        }
        System.exit(0);
    }
}
