/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/CameraViewer.java
 * Objetivo:  Arrancar la IA de la PC (deteccion_efectos.py) y leer su video MJPEG y la escena detectada para la interfaz
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/**
 * Cámara + IA dentro de la interfaz. Arranca el programa de la PC {@code servidor/ia/deteccion_efectos.py --interfaz}
 * (toma el video por USB si la ESP32-CAM está conectada; si no, por WiFi con la IP de la cámara) y lee de él:
 * <ul>
 *   <li>{@code http://localhost:8080/stream}: el video MJPEG (cada foto JPEG se entrega a {@code onFrame});</li>
 *   <li>{@code http://localhost:8080/estado}: JSON con la escena detectada y las probabilidades (a {@code onStatus}).</li>
 * </ul>
 * El programa de Python termina solo si la interfaz deja de preguntarle (y {@link #stop()} lo cierra).
 */
public class CameraViewer {

    public static final String BASE = "http://localhost:8080";
    private static final String SCRIPT = "deteccion_efectos.py";

    private Process process;
    private Path log;
    private volatile boolean running;
    private Thread videoThread;
    private Thread statusThread;

    /** Arranca el programa de IA (si no está ya corriendo) y empieza a leer video y estado. */
    public synchronized String start(String cameraIp, Consumer<byte[]> onFrame, Consumer<String> onStatus,
                                     Consumer<String> onMessage) throws IOException {
        String message;
        if (isUp()) {
            message = "Conectado a la IA de la cámara";
        } else {
            launch(cameraIp);
            message = "Iniciando la IA (tarda unos segundos)...";
        }
        running = true;
        videoThread = daemon("camara-video", () -> readVideo(onFrame, onMessage));
        statusThread = daemon("camara-estado", () -> readStatus(onStatus));
        return message;
    }

    /**
     * Deja de leer video y estado (al cerrar la ventana Cámara). El programa de IA sigue vivo por si
     * lo usa la IA automática de la línea de tiempo; se cierra solo si nadie le pregunta en 20 s.
     */
    public synchronized void stop() {
        running = false;
        if (videoThread != null) videoThread.interrupt();
        if (statusThread != null) statusThread.interrupt();
    }

    /** Arranca el programa de IA si no está corriendo (lo usa la IA automática). */
    public synchronized void ensureServer(String cameraIp) throws IOException {
        if (!isUp() && (process == null || !process.isAlive())) launch(cameraIp);
    }

    /** Estado actual de la IA (JSON de /estado) o null si todavía no responde. */
    public static String fetchStatus() {
        try {
            HttpURLConnection c = open("/estado", 1500);
            try (InputStream in = c.getInputStream()) {
                return new String(in.readAllBytes(), StandardCharsets.UTF_8);
            }
        } catch (IOException e) {
            return null;
        }
    }

    /**
     * La IA analiza el cuadro del segundo {@code seconds} del video {@code file} (el que reproduce la interfaz).
     * Devuelve un JSON como el de /estado, o null si la IA aún no responde o no pudo leer el video.
     */
    public static String classifyVideo(File file, double seconds) {
        try {
            String query = "/video?archivo=" + java.net.URLEncoder.encode(file.getAbsolutePath(), StandardCharsets.UTF_8)
                    + "&t=" + String.format(java.util.Locale.ROOT, "%.2f", seconds);
            HttpURLConnection c = open(query, 4000);
            int code = c.getResponseCode();
            if (code == 500 && c.getErrorStream() != null) {          // {"error": "..."}: la IA no pudo leer el video
                try (InputStream in = c.getErrorStream()) {
                    return new String(in.readAllBytes(), StandardCharsets.UTF_8);
                }
            }
            if (code != 200) return null;
            try (InputStream in = c.getInputStream()) {
                String body = new String(in.readAllBytes(), StandardCharsets.UTF_8);
                return body.stripLeading().startsWith("{") ? body : null;   // programa de IA anterior (sin /video)
            }
        } catch (IOException e) {
            return null;
        }
    }

    /** Cierra todo, incluido el programa de IA (al salir de la interfaz). */
    public synchronized void shutdown() {
        stop();
        if (process != null && process.isAlive()) {
            process.descendants().forEach(ProcessHandle::destroy);   // py.exe abre python.exe
            process.destroy();
        }
        process = null;
    }

    // ------------------------------------------------------------------ programa de Python

    private void launch(String cameraIp) throws IOException {
        Path script = findScript();
        if (script == null) {
            throw new IOException("no se encontró servidor/ia/" + SCRIPT + " (ejecuta la interfaz desde el repositorio)");
        }
        Path serverDir = script.getParent().getParent();             // servidor/ (carpeta de trabajo de la IA)
        List<String> command = new ArrayList<>(pythonCommand(serverDir));
        command.addAll(List.of("-u", serverDir.relativize(script).toString(), "--interfaz"));
        if (cameraIp != null && !cameraIp.isBlank()) {
            command.add("--ip");
            command.add(cameraIp.trim());
        }
        ProcessBuilder builder = new ProcessBuilder(command)
                .directory(serverDir.toFile())
                .redirectErrorStream(true)
                .redirectOutput(serverDir.resolve("deteccion.log").toFile());
        // IntelliJ puede dejar variables (entorno virtual, etc.) que hacen usar otro Python sin OpenCV
        builder.environment().remove("VIRTUAL_ENV");
        builder.environment().remove("PYTHONNOUSERSITE");
        builder.environment().remove("PYTHONHOME");
        // Librerías instaladas con "pip --user" (OpenCV, torch...): se le indican a Python explícitamente
        File python = new File(command.get(0));
        boolean inVenv = python.getParentFile() != null && python.getParentFile().getParentFile() != null
                && new File(python.getParentFile().getParentFile(), "pyvenv.cfg").isFile();
        String version = python.getParentFile() != null && !inVenv
                ? python.getParentFile().getName() : "";
        File userSite = new File(System.getProperty("user.home"),
                "AppData\\Roaming\\Python\\" + version + "\\site-packages");
        if (version.startsWith("Python") && userSite.isDirectory()) {
            builder.environment().put("PYTHONPATH", userSite.getAbsolutePath());
        } else {
            builder.environment().remove("PYTHONPATH");
        }
        builder.environment().putIfAbsent("APPDATA", System.getProperty("user.home") + "\\AppData\\Roaming");
        log = serverDir.resolve("deteccion.log");
        process = builder.start();
    }

    /**
     * Python a usar. El entorno con OpenCV, torch, etc. vive FUERA del repositorio (pesa ~1 GB), en este orden:
     * la carpeta de la variable CINESPHERE_VENV, %LOCALAPPDATA%\CineSphere\venv (la normal; se crea con
     * py -3 -m venv %LOCALAPPDATA%\CineSphere\venv y su python.exe -m pip install -r requirements.txt)
     * y, por compatibilidad, servidor/.venv. Si no hay ninguno, el Python instalado en
     * %LOCALAPPDATA%\Programs\Python\Python3xx.
     */
    private static List<String> pythonCommand(Path serverDir) {
        List<Path> venvs = new ArrayList<>();
        String custom = System.getenv("CINESPHERE_VENV");
        if (custom != null && !custom.isBlank()) venvs.add(Path.of(custom.trim()));
        String localAppData = System.getenv("LOCALAPPDATA");
        Path local = localAppData != null && !localAppData.isBlank()
                ? Path.of(localAppData)
                : Path.of(System.getProperty("user.home"), "AppData", "Local");
        venvs.add(local.resolve("CineSphere").resolve("venv"));
        venvs.add(serverDir.resolve(".venv"));
        for (Path dir : venvs) {
            Path venv = dir.resolve("Scripts").resolve("python.exe");
            if (Files.isRegularFile(venv)) return List.of(venv.toString());
        }
        File programs = new File(System.getProperty("user.home"), "AppData\\Local\\Programs\\Python");
        File[] dirs = programs.listFiles((d, name) -> name.matches("Python3\\d+"));
        if (dirs != null && dirs.length > 0) {
            java.util.Arrays.sort(dirs);
            for (int i = dirs.length - 1; i >= 0; i--) {
                File exe = new File(dirs[i], "python.exe");
                if (exe.isFile()) return List.of(exe.getAbsolutePath());
            }
        }
        return List.of("py", "-3");
    }

    /** Si el programa de IA se cerró, devuelve la última línea de su registro (el error). */
    private String deathReason() {
        Process p = process;
        if (p == null || p.isAlive()) return null;
        try {
            List<String> lines = Files.readAllLines(log, StandardCharsets.UTF_8);
            for (int i = lines.size() - 1; i >= 0; i--) {
                String line = lines.get(i).strip();
                if (!line.isEmpty()) return line;
            }
        } catch (IOException ignored) {
            // sin registro
        }
        return "terminó sin mensaje";
    }

    private static boolean isUp() {
        try {
            HttpURLConnection c = open("/estado", 800);
            int code = c.getResponseCode();
            c.disconnect();
            return code == 200;
        } catch (IOException e) {
            return false;
        }
    }

    // ------------------------------------------------------------------ lectura

    private void readStatus(Consumer<String> onStatus) {
        while (running) {
            try {
                HttpURLConnection c = open("/estado", 2000);
                try (InputStream in = c.getInputStream()) {
                    onStatus.accept(new String(in.readAllBytes(), StandardCharsets.UTF_8));
                }
            } catch (IOException e) {
                onStatus.accept(null);       // todavía no arranca o ya se cerró
            }
            if (!sleep(400)) return;
        }
    }

    private void readVideo(Consumer<byte[]> onFrame, Consumer<String> onMessage) {
        while (running) {
            try {
                HttpURLConnection c = open("/stream", 3000);
                c.setReadTimeout(15000);
                try (InputStream in = c.getInputStream()) {
                    onMessage.accept("Recibiendo video de la cámara");
                    splitJpegs(in, onFrame);
                }
            } catch (IOException e) {
                String reason = deathReason();
                if (reason != null) {
                    onMessage.accept("La IA de la cámara se cerró: " + reason
                            + "  (detalle en servidor/deteccion.log)");
                    running = false;
                    return;
                }
                onMessage.accept("Cargando la IA y buscando la cámara...");
            }
            if (!sleep(1000)) return;
        }
    }

    /** Separa las fotos JPEG del MJPEG buscando FF D8 ... FF D9. */
    private void splitJpegs(InputStream in, Consumer<byte[]> onFrame) throws IOException {
        ByteArrayOutputStream jpg = new ByteArrayOutputStream(64 * 1024);
        byte[] buf = new byte[16 * 1024];
        boolean inside = false;
        int prev = -1;
        int n;
        while (running && (n = in.read(buf)) != -1) {
            for (int i = 0; i < n; i++) {
                int b = buf[i] & 0xFF;
                if (!inside) {
                    if (prev == 0xFF && b == 0xD8) {
                        inside = true;
                        jpg.reset();
                        jpg.write(0xFF);
                        jpg.write(0xD8);
                    }
                } else {
                    jpg.write(b);
                    if (prev == 0xFF && b == 0xD9) {
                        onFrame.accept(jpg.toByteArray());
                        inside = false;
                        b = -1;
                    }
                }
                prev = b;
            }
        }
    }

    private static HttpURLConnection open(String path, int timeoutMs) throws IOException {
        HttpURLConnection c = (HttpURLConnection) URI.create(BASE + path).toURL().openConnection();
        c.setConnectTimeout(timeoutMs);
        c.setReadTimeout(timeoutMs);
        return c;
    }

    private static Thread daemon(String name, Runnable task) {
        Thread t = new Thread(task, name);
        t.setDaemon(true);
        t.start();
        return t;
    }

    private static boolean sleep(long ms) {
        try {
            Thread.sleep(ms);
            return true;
        } catch (InterruptedException e) {
            return false;
        }
    }

    /** Busca servidor/ia/deteccion_efectos.py subiendo desde la carpeta de trabajo (interfaz/ -> repo). */
    private static Path findScript() {
        File dir = new File(System.getProperty("user.dir")).getAbsoluteFile();
        for (int i = 0; i < 5 && dir != null; i++, dir = dir.getParentFile()) {
            Path candidate = dir.toPath().resolve("servidor").resolve("ia").resolve(SCRIPT);
            if (Files.isRegularFile(candidate)) return candidate;
        }
        return null;
    }
}
