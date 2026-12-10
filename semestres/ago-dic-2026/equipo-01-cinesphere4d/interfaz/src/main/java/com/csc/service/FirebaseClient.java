/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/service/FirebaseClient.java
 * Objetivo:  Cliente de Firebase Realtime Database por API REST, autenticado con la llave de cuenta de servicio
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.service;

import java.io.File;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.spec.PKCS8EncodedKeySpec;
import java.time.Duration;
import java.util.Base64;
import java.util.Map;

/**
 * Firebase Realtime Database por su API REST, sin librerías (Java no necesita firebase-admin).
 *
 * <p>Usa la misma llave de cuenta de servicio que el servidor Python. Se configura con
 * {@code firebase/config_local.json} en la raíz del repositorio (no se sube a GitHub):</p>
 * <pre>
 * {"databaseURL": "https://cinesphere-xxxx-default-rtdb.firebaseio.com",
 *  "llave": "llave_servicio.json"}          (ruta de la llave, relativa a la carpeta firebase/)
 * </pre>
 * Con la llave se firma un JWT (RS256) y se cambia por un token de acceso de Google de 1 hora.
 * Si no hay configuración, {@link #isConfigured()} es false y la interfaz guarda solo en la PC.
 * Todos los métodos de red bloquean: llámalos fuera del hilo de JavaFX.
 */
public class FirebaseClient {

    public static final String CONFIG_FILE = "config_local.json";
    private static final String TOKEN_URL = "https://oauth2.googleapis.com/token";
    private static final String SCOPES = "https://www.googleapis.com/auth/firebase.database "
            + "https://www.googleapis.com/auth/userinfo.email";

    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(6)).build();
    private String databaseUrl;
    private String clientEmail;
    private PrivateKey privateKey;
    private String problem;           // por qué no está configurado (para mostrarlo)
    private String token;
    private long tokenExpires;

    public FirebaseClient() {
        try {
            load();
        } catch (Exception e) {
            problem = e.getMessage();
            databaseUrl = null;
        }
    }

    public boolean isConfigured() { return databaseUrl != null && privateKey != null; }

    /** Texto para la interfaz: base de datos en uso o por qué no hay nube. */
    public String describe() {
        return isConfigured() ? "Firebase: " + databaseUrl.replaceFirst("^https://", "") : "Sin Firebase (" + problem + ")";
    }

    // ------------------------------------------------------------------ configuración

    private void load() throws Exception {
        Path dir = findFirebaseDir();
        if (dir == null) throw new IOException("no se encontró la carpeta firebase/");
        Path config = dir.resolve(CONFIG_FILE);
        if (!Files.isRegularFile(config)) {
            throw new IOException("falta firebase/" + CONFIG_FILE + "; ver docs/firebase_guia.md");
        }
        Map<String, Object> cfg = Json.parseObject(Files.readString(config, StandardCharsets.UTF_8));
        String url = Json.str(cfg, "databaseURL", "").trim().replaceAll("/+$", "");
        if (!url.startsWith("https://")) throw new IOException("databaseURL vacío en " + CONFIG_FILE);
        Path keyFile = dir.resolve(Json.str(cfg, "llave", "llave_servicio.json"));
        if (!Files.isRegularFile(keyFile)) throw new IOException("falta la llave " + keyFile.getFileName());
        Map<String, Object> key = Json.parseObject(Files.readString(keyFile, StandardCharsets.UTF_8));
        clientEmail = Json.str(key, "client_email", null);
        String pem = Json.str(key, "private_key", null);
        if (clientEmail == null || pem == null) throw new IOException("la llave no es de cuenta de servicio");
        String base64 = pem.replaceAll("-----[A-Z ]+-----", "").replaceAll("\\s", "");
        privateKey = KeyFactory.getInstance("RSA")
                .generatePrivate(new PKCS8EncodedKeySpec(Base64.getDecoder().decode(base64)));
        databaseUrl = url;
    }

    /** Busca la carpeta firebase/ subiendo desde la carpeta de trabajo (interfaz/ -> repo). */
    public static Path findFirebaseDir() {
        String env = System.getenv("CINESPHERE_FIREBASE");
        if (env != null && Files.isDirectory(Path.of(env))) return Path.of(env);
        File dir = new File(System.getProperty("user.dir")).getAbsoluteFile();
        for (int i = 0; i < 5 && dir != null; i++, dir = dir.getParentFile()) {
            Path candidate = dir.toPath().resolve("firebase");
            if (Files.isRegularFile(candidate.resolve("esquema.md")) || Files.isRegularFile(candidate.resolve(CONFIG_FILE))) {
                return candidate;
            }
        }
        return null;
    }

    // ------------------------------------------------------------------ token de Google

    private synchronized String accessToken() throws IOException, InterruptedException {
        long now = System.currentTimeMillis() / 1000;
        if (token != null && now < tokenExpires - 300) return token;
        Base64.Encoder b64 = Base64.getUrlEncoder().withoutPadding();
        String header = b64.encodeToString("{\"alg\":\"RS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        String claims = b64.encodeToString(Json.write(Map.of(
                "iss", clientEmail, "scope", SCOPES, "aud", TOKEN_URL,
                "iat", now, "exp", now + 3600)).getBytes(StandardCharsets.UTF_8));
        String unsigned = header + "." + claims;
        String jwt;
        try {
            Signature sig = Signature.getInstance("SHA256withRSA");
            sig.initSign(privateKey);
            sig.update(unsigned.getBytes(StandardCharsets.UTF_8));
            jwt = unsigned + "." + b64.encodeToString(sig.sign());
        } catch (Exception e) {
            throw new IOException("no se pudo firmar con la llave: " + e.getMessage(), e);
        }
        String form = "grant_type=" + URLEncoder.encode("urn:ietf:params:oauth:grant-type:jwt-bearer", StandardCharsets.UTF_8)
                + "&assertion=" + jwt;
        HttpRequest req = HttpRequest.newBuilder(URI.create(TOKEN_URL))
                .timeout(Duration.ofSeconds(10))
                .header("Content-Type", "application/x-www-form-urlencoded")
                .POST(HttpRequest.BodyPublishers.ofString(form)).build();
        HttpResponse<String> res = http.send(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        Map<String, Object> body = Json.parseObject(res.body());
        if (res.statusCode() != 200 || !(body.get("access_token") instanceof String t)) {
            throw new IOException("Google rechazó la llave (" + res.statusCode() + "): "
                    + Json.str(body, "error_description", Json.str(body, "error", res.body())));
        }
        token = t;
        tokenExpires = now + (long) Json.num(body, "expires_in", 3600);
        return token;
    }

    // ------------------------------------------------------------------ base de datos

    /** Lee {@code path} (p. ej. "presets"); devuelve el JSON o "null" si no existe. */
    public String get(String path) throws IOException, InterruptedException {
        return send("GET", path, null);
    }

    /** Escribe (reemplaza) {@code path}. */
    public void put(String path, Object value) throws IOException, InterruptedException {
        send("PUT", path, Json.write(value));
    }

    /** Actualiza solo los campos dados de {@code path}. */
    public void patch(String path, Map<String, Object> fields) throws IOException, InterruptedException {
        send("PATCH", path, Json.write(fields));
    }

    /** Agrega un hijo con clave automática (ordenada por fecha); devuelve la clave. */
    public String push(String path, Object value) throws IOException, InterruptedException {
        return Json.str(Json.parseObject(send("POST", path, Json.write(value))), "name", null);
    }

    public void delete(String path) throws IOException, InterruptedException {
        send("DELETE", path, null);
    }

    private String send(String method, String path, String body) throws IOException, InterruptedException {
        if (!isConfigured()) throw new IOException(describe());
        String url = databaseUrl + "/" + path.replaceAll("^/+", "") + ".json";
        HttpRequest.Builder b = HttpRequest.newBuilder(URI.create(url))
                .timeout(Duration.ofSeconds(10))
                .header("Authorization", "Bearer " + accessToken())
                .header("Content-Type", "application/json; charset=utf-8");
        b.method(method, body == null ? HttpRequest.BodyPublishers.noBody()
                : HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8));
        HttpResponse<String> res = http.send(b.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        if (res.statusCode() / 100 != 2) {
            String error = Json.str(Json.parseObject(safeObject(res.body())), "error", res.body());
            throw new IOException("Firebase respondió " + res.statusCode() + ": " + error);
        }
        return res.body();
    }

    private static String safeObject(String text) {
        return text != null && text.trim().startsWith("{") ? text : "{}";
    }
}
