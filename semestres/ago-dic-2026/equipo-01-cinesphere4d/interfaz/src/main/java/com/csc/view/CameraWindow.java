/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/view/CameraWindow.java
 * Objetivo:  Ventana "Cámara": video de la cámara con la escena que detecta la IA y una barra de probabilidad por clase
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.view;

import com.csc.service.CameraViewer;
import javafx.application.Platform;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Scene;
import javafx.scene.control.Label;
import javafx.scene.control.ProgressBar;
import javafx.scene.image.Image;
import javafx.scene.image.ImageView;
import javafx.scene.layout.BorderPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.StackPane;
import javafx.scene.layout.VBox;
import javafx.stage.Stage;
import javafx.stage.Window;
import org.kordamp.ikonli.javafx.FontIcon;

import java.io.ByteArrayInputStream;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Ventana "Cámara": video de la ESP32-CAM con el resultado de la IA (escena detectada, su porcentaje
 * y una barra por clase), sin usar el navegador. Los datos vienen de {@link CameraViewer}.
 */
public class CameraWindow extends Stage {

    /** Clases de la IA (servidor/ia/clasificador.py) con su nombre y color. */
    private static final String[][] CLASSES = {
            {"citrico", "Cítrico", "#fbbf24"},
            {"mar", "Mar", "#38bdf8"},
            {"humo_viento", "Humo / viento", "#cbd5e1"},
            {"otro", "Nada", "#64748b"},
    };
    private static final Pattern SCENE = Pattern.compile("\"escena\"\\s*:\\s*(?:\"([^\"]*)\"|null)");
    private static final Pattern CONFIDENCE = Pattern.compile("\"confianza\"\\s*:\\s*([0-9.eE-]+)");
    private static final Pattern SOURCE = Pattern.compile("\"origen\"\\s*:\\s*\"([^\"]*)\"");
    private static final Pattern FPS = Pattern.compile("\"fps\"\\s*:\\s*([0-9.]+)");

    private final CameraViewer viewer;
    private final Supplier<String> cameraIp;

    private final ImageView video = new ImageView();
    private final Label waiting = new Label("Esperando video de la cámara...");
    private final StackPane videoBox = new StackPane();
    private final Label overlay = new Label();
    private final Label sceneLabel = new Label("—");
    private final Label confidenceLabel = new Label("");
    private final Label sourceLabel = new Label("Origen: —");
    private final Label fpsLabel = new Label("");
    private final Label messageLabel = new Label("");
    private final Map<String, ProgressBar> bars = new LinkedHashMap<>();
    private final Map<String, Label> barValues = new LinkedHashMap<>();
    private volatile boolean frameQueued;

    public CameraWindow(Window owner, CameraViewer viewer, Supplier<String> cameraIp) {
        this.viewer = viewer;
        this.cameraIp = cameraIp;
        initOwner(owner);
        setTitle("Cámara - detección de escenas (IA)");
        setMinWidth(760);
        setMinHeight(440);

        video.setPreserveRatio(true);
        video.setSmooth(true);
        waiting.getStyleClass().add("dialog-hint");
        overlay.getStyleClass().add("camera-overlay");
        overlay.setVisible(false);
        StackPane.setAlignment(overlay, Pos.TOP_LEFT);
        StackPane.setMargin(overlay, new Insets(12));
        videoBox.getChildren().addAll(waiting, video, overlay);
        videoBox.getStyleClass().add("camera-video");
        videoBox.setMinSize(320, 240);
        video.fitWidthProperty().bind(videoBox.widthProperty().subtract(12));
        video.fitHeightProperty().bind(videoBox.heightProperty().subtract(12));

        BorderPane root = new BorderPane(videoBox, null, sidePanel(), null, null);
        root.getStyleClass().add("connection-dialog");
        root.setPadding(new Insets(14));
        BorderPane.setMargin(videoBox, new Insets(0, 14, 0, 0));

        Scene scene = new Scene(root, 1000, 560);
        if (owner != null && owner.getScene() != null) scene.getStylesheets().addAll(owner.getScene().getStylesheets());
        setScene(scene);
        setOnHidden(e -> viewer.stop());
    }

    private VBox sidePanel() {
        Label title = new Label("Escena detectada", new FontIcon("bi-stars"));
        title.getStyleClass().add("dialog-section-title");
        sceneLabel.getStyleClass().add("camera-scene");
        confidenceLabel.getStyleClass().add("camera-confidence");

        VBox barsBox = new VBox(8);
        for (String[] c : CLASSES) {
            Label name = new Label(c[1]);
            name.getStyleClass().add("dialog-field-label");
            Label value = new Label("0 %");
            value.getStyleClass().add("dialog-field-label");
            Region spacer = new Region();
            HBox.setHgrow(spacer, Priority.ALWAYS);
            ProgressBar bar = new ProgressBar(0);
            bar.setMaxWidth(Double.MAX_VALUE);
            bar.setStyle("-fx-accent: " + c[2] + ";");
            bars.put(c[0], bar);
            barValues.put(c[0], value);
            barsBox.getChildren().add(new VBox(3, new HBox(name, spacer, value), bar));
        }
        Label barsTitle = new Label("Probabilidad de cada escena", new FontIcon("bi-bar-chart"));
        barsTitle.getStyleClass().add("dialog-section-title");

        sourceLabel.getStyleClass().add("dialog-hint");
        fpsLabel.getStyleClass().add("dialog-hint");
        messageLabel.getStyleClass().add("dialog-hint");
        messageLabel.setWrapText(true);

        VBox sceneBox = new VBox(6, title, sceneLabel, confidenceLabel);
        sceneBox.getStyleClass().add("dialog-section");
        VBox barsSection = new VBox(10, barsTitle, barsBox);
        barsSection.getStyleClass().add("dialog-section");
        VBox info = new VBox(4, sourceLabel, fpsLabel, messageLabel);

        VBox panel = new VBox(12, sceneBox, barsSection, info);
        panel.setPrefWidth(270);
        panel.setMinWidth(250);
        return panel;
    }

    /** Muestra la ventana y arranca la cámara con la IA. */
    public void open() {
        if (isShowing()) {
            toFront();
            return;
        }
        show();
        try {
            String msg = viewer.start(cameraIp.get(), this::onFrame, this::onStatus,
                    m -> Platform.runLater(() -> messageLabel.setText(m)));
            messageLabel.setText(msg);
        } catch (Exception e) {
            messageLabel.setText("No se pudo iniciar la IA de la cámara: " + e.getMessage());
        }
    }

    // ------------------------------------------------------------------ datos (llegan en otros hilos)

    private void onFrame(byte[] jpg) {
        if (frameQueued) return;                 // si la interfaz va atrasada se salta el cuadro
        frameQueued = true;
        Image image = new Image(new ByteArrayInputStream(jpg));
        Platform.runLater(() -> {
            frameQueued = false;
            if (!image.isError()) {
                video.setImage(image);
                waiting.setVisible(false);
            }
        });
    }

    private void onStatus(String json) {
        Platform.runLater(() -> showStatus(json));
    }

    private void showStatus(String json) {
        if (json == null) {
            sourceLabel.setText("Origen: esperando a la IA...");
            return;
        }
        Matcher m = SOURCE.matcher(json);
        if (m.find()) sourceLabel.setText("Video por: " + m.group(1));
        m = FPS.matcher(json);
        if (m.find()) fpsLabel.setText("Velocidad: " + m.group(1) + " cuadros/s");

        for (String[] c : CLASSES) {
            Matcher p = Pattern.compile("\"" + c[0] + "\"\\s*:\\s*\\{[^}]*\"p\"\\s*:\\s*([0-9.eE-]+)").matcher(json);
            double value = p.find() ? Double.parseDouble(p.group(1)) : 0;
            bars.get(c[0]).setProgress(value);
            barValues.get(c[0]).setText(String.format(Locale.ROOT, "%.0f %%", value * 100));
        }

        Matcher s = SCENE.matcher(json);
        String key = s.find() ? s.group(1) : null;
        Matcher conf = CONFIDENCE.matcher(json);
        double confidence = conf.find() ? Double.parseDouble(conf.group(1)) : 0;
        String[] info = classInfo(key);
        if (info == null) {
            sceneLabel.setText("Nada");
            sceneLabel.setStyle("-fx-text-fill: -cs-text-muted;");
            confidenceLabel.setText("Ninguna escena supera el umbral");
            overlay.setVisible(false);
            videoBox.setStyle("");
        } else {
            String pct = String.format(Locale.ROOT, "%.1f %%", confidence * 100);
            sceneLabel.setText(info[1]);
            sceneLabel.setStyle("-fx-text-fill: " + info[2] + ";");
            confidenceLabel.setText("Confianza: " + pct);
            overlay.setText(info[1] + "  " + pct);
            overlay.setStyle("-fx-text-fill: " + info[2] + ";");
            overlay.setVisible(true);
            videoBox.setStyle("-fx-border-color: " + info[2] + "; -fx-border-width: 4;");
        }
    }

    private static String[] classInfo(String key) {
        if (key == null) return null;
        for (String[] c : CLASSES) if (c[0].equals(key)) return c;
        return null;
    }
}
