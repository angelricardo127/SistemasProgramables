/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/BluetoothEsp32Client.java
 * Objetivo:  Cliente Bluetooth Low Energy (servicio UART de Nordic) para mandar órdenes JSON con PIN al ESP32
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import org.simplejavable.Adapter;
import org.simplejavable.BluetoothUUID;
import org.simplejavable.Peripheral;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Cliente Bluetooth Low Energy para el ESP32 en modo BLE (firmware: COMM_MODE = "BLE", net/ble_server.py).
 *
 * Usa el servicio "UART" de Nordic: se escribe en RX y el ESP32 responde por notificaciones en TX.
 * Cada mensaje es una línea JSON {"cmd": ..., "data": ...}; lo primero que se envía es el PIN
 * ({"cmd": "auth", "pin": ...}) y sin él el ESP32 no ejecuta nada.
 *
 * Todas las operaciones de Bluetooth corren en un único hilo, una detrás de otra.
 */
public class BluetoothEsp32Client implements Esp32Client {

    public static final String DEFAULT_NAME = "CineSphere";

    private static final BluetoothUUID SERVICE = new BluetoothUUID("6e400001-b5a3-f393-e0a9-e50e24dcca9e");
    private static final BluetoothUUID RX = new BluetoothUUID("6e400002-b5a3-f393-e0a9-e50e24dcca9e");
    private static final BluetoothUUID TX = new BluetoothUUID("6e400003-b5a3-f393-e0a9-e50e24dcca9e");

    private static final long SCAN_TIMEOUT_MS = 8000;
    private static final long RESPONSE_TIMEOUT_MS = 4000;
    private static final Pattern OK_FALSE = Pattern.compile("\"ok\"\\s*:\\s*false");
    private static final Pattern ERROR = Pattern.compile("\"error\"\\s*:\\s*\"([^\"]*)\"");

    private final String name;
    private final String pin;
    private final ExecutorService io = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "esp32-bluetooth");
        t.setDaemon(true);
        return t;
    });
    private final BlockingQueue<String> lines = new LinkedBlockingQueue<>();
    private final ByteArrayOutputStream incoming = new ByteArrayOutputStream();

    private volatile Peripheral peripheral;
    private volatile boolean linked;   // conectado y con el PIN aceptado

    public BluetoothEsp32Client(String name, String pin) {
        this.name = name == null || name.isBlank() ? DEFAULT_NAME : name.trim();
        this.pin = pin == null ? "" : pin.trim();
    }

    // ------------------------------------------------------------------ órdenes

    @Override
    public CompletableFuture<String> connect() {
        return run(() -> {
            open();
            return request("{\"cmd\":\"status\"}", RESPONSE_TIMEOUT_MS);
        });
    }

    @Override
    public CompletableFuture<String> status() { return command("status", null); }

    @Override
    public CompletableFuture<String> uploadSequence(String json) { return command("sequence", json); }

    @Override
    public CompletableFuture<String> play(double fromSeconds) {
        return command("play", String.format(Locale.ROOT, "{\"time\":%.3f}", fromSeconds));
    }

    @Override
    public CompletableFuture<String> pause() { return command("pause", null); }

    @Override
    public CompletableFuture<String> stop() { return command("stop", null); }

    @Override
    public CompletableFuture<String> test(String eventJson) { return command("test", eventJson); }

    @Override
    public CompletableFuture<String> camWifi(String json) { return command("cam_wifi", json); }

    @Override
    public CompletableFuture<String> camStatus() { return command("cam_status", null); }

    @Override
    public synchronized void close() {
        if (io.isShutdown()) return;      // ya cerrado (p. ej. Desconectar y luego Conectar)
        io.execute(() -> {
            linked = false;
            Peripheral p = peripheral;
            peripheral = null;
            if (p != null) {
                try {
                    if (p.isConnected()) p.disconnect();
                } catch (RuntimeException ignored) {
                    // ya estaba desconectado
                }
            }
        });
        io.shutdown();
    }

    @Override
    public String describe() { return "Bluetooth " + name; }

    // ------------------------------------------------------------------ conexión

    private void open() throws IOException, InterruptedException {
        if (linked && peripheral != null && peripheral.isConnected()) return;
        linked = false;

        if (!Adapter.isBluetoothEnabled()) throw new IOException("el Bluetooth de la PC está apagado");
        List<Adapter> adapters = Adapter.getAdapters();
        if (adapters.isEmpty()) throw new IOException("la PC no tiene adaptador Bluetooth");
        Adapter adapter = adapters.get(0);

        Peripheral found = scan(adapter);
        if (found == null) {
            throw new IOException("no se encontró \"" + name + "\". ¿El ESP32 está encendido y en modo Bluetooth?");
        }

        found.setEventListener(new Peripheral.EventListener() {
            @Override
            public void onDisconnected() { linked = false; }
        });
        log("encontrado " + found.getIdentifier() + " [" + found.getAddress() + "], conectando...");
        found.connect();
        log("conectado, MTU " + found.getMtu());
        peripheral = found;
        synchronized (incoming) { incoming.reset(); }
        lines.clear();
        found.notify(SERVICE, TX, this::onData);
        log("notificaciones activas, enviando PIN");

        String reply = request("{\"cmd\":\"auth\",\"pin\":\"" + escape(pin) + "\"}", RESPONSE_TIMEOUT_MS);
        if (!reply.contains("\"auth\": true") && !reply.contains("\"auth\":true")) {
            throw new IOException("PIN incorrecto");
        }
        linked = true;
    }

    private Peripheral scan(Adapter adapter) throws InterruptedException {
        adapter.scanStart();
        try {
            long end = System.currentTimeMillis() + SCAN_TIMEOUT_MS;
            while (System.currentTimeMillis() < end) {
                for (Peripheral p : adapter.scanGetResults()) {
                    if (name.equalsIgnoreCase(p.getIdentifier())) return p;
                }
                Thread.sleep(250);
            }
            StringBuilder seen = new StringBuilder();
            for (Peripheral p : adapter.scanGetResults()) seen.append(" '").append(p.getIdentifier()).append("'");
            log("no se encontró '" + name + "'. Dispositivos vistos:" + seen);
            return null;
        } finally {
            adapter.scanStop();
        }
    }

    // ------------------------------------------------------------------ envío y recepción

    private CompletableFuture<String> command(String cmd, String dataJson) {
        String message = dataJson == null || dataJson.isBlank()
                ? "{\"cmd\":\"" + cmd + "\"}"
                : "{\"cmd\":\"" + cmd + "\",\"data\":" + dataJson + "}";
        // Una secuencia grande tarda más en viajar: se da 1 s extra por cada 4 KB
        long timeout = RESPONSE_TIMEOUT_MS + message.length() / 4;
        return run(() -> {
            if (!linked || peripheral == null || !peripheral.isConnected()) {
                linked = false;
                throw new IOException("se perdió la conexión Bluetooth con el ESP32");
            }
            return request(message, timeout);
        });
    }

    /** Envía una línea JSON (en trozos del tamaño del MTU) y espera la línea de respuesta. */
    private String request(String json, long timeoutMs) throws IOException, InterruptedException {
        Peripheral p = peripheral;
        lines.clear();
        byte[] data = (json + "\n").getBytes(StandardCharsets.UTF_8);
        int size = Math.max(20, p.getMtu() - 3);
        for (int i = 0; i < data.length; i += size) {
            p.writeRequest(SERVICE, RX, Arrays.copyOfRange(data, i, Math.min(data.length, i + size)));
        }
        // La consulta de estado se repite cada 5 s: no se traza para no llenar la consola
        boolean trace = !json.equals("{\"cmd\":\"status\"}");
        if (trace) log("-> " + data.length + " bytes en trozos de " + size);
        // (la red de la cámara lleva contraseña: nunca se imprime el contenido de lo enviado)
        String reply = lines.poll(timeoutMs, TimeUnit.MILLISECONDS);
        if (trace || reply == null) {
            log("<- " + (reply == null ? "(nada)" : reply.length() > 120 ? reply.substring(0, 120) + "..." : reply));
        }
        if (reply == null) throw new IOException("el ESP32 no respondió a tiempo");
        if (OK_FALSE.matcher(reply).find()) {
            Matcher m = ERROR.matcher(reply);
            throw new IOException(m.find() ? m.group(1) : reply);
        }
        return reply;
    }

    /** Llega en el hilo de SimpleJavaBLE: junta los trozos y separa por "\n". */
    private void onData(byte[] chunk) {
        synchronized (incoming) {
            for (byte b : chunk) {
                if (b == '\n') {
                    lines.add(incoming.toString(StandardCharsets.UTF_8));
                    incoming.reset();
                } else {
                    incoming.write(b);
                }
            }
        }
    }

    private CompletableFuture<String> run(BleTask task) {
        if (io.isShutdown()) {
            return CompletableFuture.failedFuture(new IOException("la conexión Bluetooth ya se cerró"));
        }
        return CompletableFuture.supplyAsync(() -> {
            try {
                return task.call();
            } catch (IOException e) {
                throw new CompletionException(e);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new CompletionException(new IOException("operación cancelada"));
            } catch (RuntimeException | LinkageError e) {
                // Errores de SimpleJavaBLE (desconexión, servicio no encontrado, etc.)
                linked = false;
                log("error: " + e);
                String msg = e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
                throw new CompletionException(new IOException("Bluetooth: " + msg, e));
            }
        }, io);
    }

    /** Traza en la consola (útil para diagnosticar la conexión). */
    private static void log(String text) {
        System.out.println("[Bluetooth] " + text);
    }

    private static String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    @FunctionalInterface
    private interface BleTask {
        String call() throws IOException, InterruptedException;
    }
}
