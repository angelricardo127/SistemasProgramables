/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/view/ConnectionDialog.java
 * Objetivo:  Ventana de conexión: ESP32 (Bluetooth/WiFi y PIN), red WiFi para la cámara, Firebase y estado de la ESP32-CAM
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.view;

import com.csc.model.ConnectionModel;
import com.csc.model.ConnectionState;
import com.csc.model.Transport;
import javafx.beans.binding.Bindings;
import javafx.beans.binding.BooleanBinding;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Scene;
import javafx.scene.control.Button;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Hyperlink;
import javafx.scene.control.Label;
import javafx.scene.control.PasswordField;
import javafx.scene.control.TextField;
import javafx.scene.control.Tooltip;
import javafx.scene.layout.GridPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.VBox;
import javafx.stage.Stage;
import javafx.stage.StageStyle;
import javafx.stage.Window;
import org.kordamp.ikonli.javafx.FontIcon;

import java.util.function.BiConsumer;

/**
 * Ventana flotante con toda la configuración de conexión, para no saturar la ventana principal:
 * <ul>
 *   <li>ESP32: medio (Bluetooth o WiFi), nombre/IP, PIN y botón Conectar.</li>
 *   <li>Red WiFi e internet (general): la red y contraseña se mandan a la cámara (por el ESP32 y UART) y,
 *       con el mismo botón, se prueba la conexión a la nube (Firebase), que usa el internet de la PC.</li>
 *   <li>ESP32-CAM: estado (enlace UART, WiFi, IP) y botón para ver el video con la IA.</li>
 * </ul>
 * No es modal: puede quedarse abierta mientras se edita la línea de tiempo.
 */
public class ConnectionDialog extends Stage {

    private final ConnectionModel model;

    private final ComboBox<Transport> transportBox = new ComboBox<>();
    private final TextField hostField = new TextField();
    private final PasswordField pinField = new PasswordField();
    private final Button connectButton = new Button("Conectar", new FontIcon("bi-plug"));
    private final Label espState = new Label();
    private final FontIcon espIcon = new FontIcon("bi-wifi-off");

    private final Label camState = new Label();
    private final FontIcon camIcon = new FontIcon("bi-camera-video-off");
    private final Hyperlink camVideo = new Hyperlink();
    private final TextField ssidField = new TextField();
    private final PasswordField passwordField = new PasswordField();
    private final Button sendWifiButton = new Button("Conectar", new FontIcon("bi-wifi"));
    private final Label cloudState = new Label("Firebase: sin probar");
    private final FontIcon cloudIcon = new FontIcon("bi-cloud");
    private final Button testCloudButton = new Button(null, new FontIcon("bi-arrow-clockwise"));
    private Runnable onTestCloud = () -> { };
    private final Button refreshCamButton = new Button(null, new FontIcon("bi-arrow-clockwise"));
    private final Button testCamButton = new Button("Probar cámara", new FontIcon("bi-play-circle"));
    private Runnable onTestCamera = () -> { };

    private Runnable onToggleConnection = () -> { };
    private Runnable onRefreshCamera = () -> { };
    private BiConsumer<String, String> onSendCameraWifi = (ssid, password) -> { };

    public ConnectionDialog(Window owner, ConnectionModel model) {
        this.model = model;
        initOwner(owner);
        initStyle(StageStyle.UTILITY);
        setTitle("Conexión - ESP32 y cámara");
        setResizable(false);

        VBox root = new VBox(14, espSection(), networkSection(), camSection(), footer());
        root.getStyleClass().add("connection-dialog");
        root.setPadding(new Insets(16));
        root.setPrefWidth(430);

        Scene scene = new Scene(root);
        if (owner != null && owner.getScene() != null) {
            scene.getStylesheets().addAll(owner.getScene().getStylesheets());
        }
        setScene(scene);

        bindEsp();
        bindCamera();
    }

    // ------------------------------------------------------------------ ESP32

    private VBox espSection() {
        transportBox.setId("transportBox");
        transportBox.getStyleClass().add("transport-box");
        transportBox.setMaxWidth(Double.MAX_VALUE);
        hostField.setId("hostField");
        hostField.getStyleClass().add("host-field");
        pinField.setId("pinField");
        pinField.getStyleClass().add("pin-field");
        pinField.setPromptText("PIN");
        connectButton.setId("connectButton");
        connectButton.getStyleClass().add("accent-button");
        connectButton.setMaxWidth(Double.MAX_VALUE);
        connectButton.setOnAction(e -> onToggleConnection.run());
        espState.setGraphic(espIcon);
        espState.getStyleClass().add("connection-state");

        Label pinLabel = fieldLabel("PIN");
        GridPane grid = grid();
        grid.addRow(0, fieldLabel("Medio"), transportBox);
        Label hostLabel = fieldLabel("Dirección");
        grid.addRow(1, hostLabel, hostField);
        grid.addRow(2, pinLabel, pinField);
        hostLabel.textProperty().bind(Bindings.createStringBinding(
                () -> model.getTransport() == Transport.BLUETOOTH ? "Nombre" : "IP", model.transportProperty()));

        BooleanBinding bluetooth = Bindings.createBooleanBinding(
                () -> model.getTransport() == Transport.BLUETOOTH, model.transportProperty());
        pinField.visibleProperty().bind(bluetooth);
        pinField.managedProperty().bind(bluetooth);
        pinLabel.visibleProperty().bind(bluetooth);
        pinLabel.managedProperty().bind(bluetooth);

        Tooltip hostTip = new Tooltip();
        hostTip.textProperty().bind(Bindings.createStringBinding(
                () -> model.getTransport().getAddressHint(), model.transportProperty()));
        hostField.setTooltip(hostTip);
        pinField.setTooltip(new Tooltip("PIN del ESP32 (BLE_PIN en config.py)"));
        transportBox.setTooltip(new Tooltip("Medio de comunicación (debe coincidir con COMM_MODE del firmware)"));

        return section("bi-cpu", "ESP32 (control de efectos)", espState, grid, connectButton);
    }

    private void bindEsp() {
        transportBox.getItems().setAll(Transport.values());
        transportBox.valueProperty().bindBidirectional(model.transportProperty());
        hostField.textProperty().bindBidirectional(model.hostProperty());
        pinField.textProperty().bindBidirectional(model.pinProperty());

        BooleanBinding busy = Bindings.createBooleanBinding(
                () -> model.getState() == ConnectionState.CONNECTED || model.getState() == ConnectionState.CONNECTING,
                model.stateProperty());
        transportBox.disableProperty().bind(busy);
        hostField.disableProperty().bind(busy);
        pinField.disableProperty().bind(busy);

        model.stateProperty().addListener((o, ov, nv) -> showEspState());
        model.transportProperty().addListener((o, ov, nv) -> showEspState());
        showEspState();
        pinField.setOnAction(e -> onToggleConnection.run());
        hostField.setOnAction(e -> onToggleConnection.run());
    }

    private void showEspState() {
        ConnectionState state = model.getState();
        espState.setText(state.getLabel());
        espIcon.setIconLiteral(state == ConnectionState.CONNECTED
                ? model.getTransport().getConnectedIcon() : state.getIconLiteral());
        for (ConnectionState s : ConnectionState.values()) espState.getStyleClass().remove(s.getStyleClass());
        espState.getStyleClass().add(state.getStyleClass());
        boolean active = state == ConnectionState.CONNECTED || state == ConnectionState.CONNECTING;
        connectButton.setText(active ? "Desconectar" : "Conectar");
        ((FontIcon) connectButton.getGraphic()).setIconLiteral(active ? "bi-x" : "bi-plug");
    }

    // ------------------------------------------------------------------ ESP32-CAM

    private VBox camSection() {
        camState.setGraphic(camIcon);
        camState.getStyleClass().add("connection-state");
        camState.setWrapText(true);
        camState.setId("camStateLabel");
        camVideo.getStyleClass().add("cam-link");
        camVideo.setOnAction(e -> onTestCamera.run());
        camVideo.setTooltip(new Tooltip("Ver la cámara con la IA dentro de la interfaz"));
        refreshCamButton.getStyleClass().add("icon-button");
        refreshCamButton.setTooltip(new Tooltip("Preguntar a la cámara su estado"));
        refreshCamButton.setOnAction(e -> onRefreshCamera.run());

        testCamButton.setId("camTestButton");
        testCamButton.getStyleClass().add("accent-button");
        testCamButton.setMaxWidth(Double.MAX_VALUE);
        testCamButton.setOnAction(e -> onTestCamera.run());
        testCamButton.setTooltip(new Tooltip("Abre la ventana Cámara: video con la escena que detecta la IA "
                + "(por USB si está conectada; si no, por WiFi)"));

        Region spacer = new Region();
        HBox.setHgrow(spacer, Priority.ALWAYS);
        HBox status = new HBox(8, camState, spacer, refreshCamButton);
        status.setAlignment(Pos.CENTER_LEFT);
        return section("bi-camera-video", "Cámara (ESP32-CAM)", status, camVideo, testCamButton);
    }

    // ------------------------------------------------------------------ red WiFi e internet (general)

    private VBox networkSection() {
        ssidField.setId("camSsidField");
        ssidField.setPromptText("Nombre de la red (2.4 GHz)");
        passwordField.setId("camPasswordField");
        passwordField.setPromptText("Contraseña");
        sendWifiButton.setId("camWifiButton");
        sendWifiButton.getStyleClass().add("accent-button");
        sendWifiButton.setMaxWidth(Double.MAX_VALUE);
        sendWifiButton.setOnAction(e -> sendWifi());
        sendWifiButton.setTooltip(new Tooltip("Manda la red a la cámara (si el ESP32 está conectado) y prueba Firebase"));
        passwordField.setOnAction(e -> sendWifi());

        cloudState.setGraphic(cloudIcon);
        cloudState.getStyleClass().add("connection-state");
        cloudState.setWrapText(true);
        cloudState.setMinHeight(Region.USE_PREF_SIZE);
        cloudState.setId("cloudStateLabel");
        testCloudButton.getStyleClass().add("icon-button");
        testCloudButton.setTooltip(new Tooltip("Probar otra vez la conexión con Firebase"));
        testCloudButton.setOnAction(e -> onTestCloud.run());
        Region spacer = new Region();
        HBox.setHgrow(spacer, Priority.ALWAYS);
        HBox cloud = new HBox(8, cloudState, spacer, testCloudButton);
        cloud.setAlignment(Pos.CENTER_LEFT);

        GridPane grid = grid();
        grid.addRow(0, fieldLabel("Red WiFi"), ssidField);
        grid.addRow(1, fieldLabel("Contraseña"), passwordField);

        Label hint = new Label("Una sola red para todo: se manda a la cámara (el ESP32 la pasa por UART; solo redes "
                + "de 2.4 GHz) y la nube (Firebase) se prueba con el internet de esta PC. "
                + "La contraseña no se guarda en la PC.");
        hint.getStyleClass().add("dialog-hint");
        hint.setWrapText(true);
        hint.setMinHeight(Region.USE_PREF_SIZE);

        return section("bi-wifi", "Red WiFi e internet", grid, sendWifiButton, cloud, hint);
    }

    /** Estado de la nube que muestra la sección de red. */
    public void setCloudState(String text, boolean ok, boolean busy) {
        cloudState.setText(text);
        cloudIcon.setIconLiteral(busy ? "bi-hourglass-split" : ok ? "bi-cloud-check" : "bi-cloud-slash");
        for (ConnectionState st : ConnectionState.values()) cloudState.getStyleClass().remove(st.getStyleClass());
        cloudState.getStyleClass().add((busy ? ConnectionState.CONNECTING : ok ? ConnectionState.CONNECTED
                : ConnectionState.ERROR).getStyleClass());
        testCloudButton.setDisable(busy);
    }

    public void setOnTestCloud(Runnable action) { onTestCloud = action; }


    private void bindCamera() {
        BooleanBinding notConnected = Bindings.createBooleanBinding(
                () -> model.getState() != ConnectionState.CONNECTED, model.stateProperty());
        refreshCamButton.disableProperty().bind(notConnected);

        Runnable update = this::showCameraState;
        model.stateProperty().addListener((o, ov, nv) -> update.run());
        model.camLinkProperty().addListener((o, ov, nv) -> update.run());
        model.camWifiProperty().addListener((o, ov, nv) -> update.run());
        model.camSsidProperty().addListener((o, ov, nv) -> update.run());
        model.camIpProperty().addListener((o, ov, nv) -> update.run());
        model.camErrorProperty().addListener((o, ov, nv) -> update.run());
        update.run();
    }

    private void showCameraState() {
        String text;
        String icon;
        String style;
        if (!model.isConnected()) {
            text = "Conéctate al ESP32 para ver la cámara";
            icon = "bi-camera-video-off";
            style = ConnectionState.DISCONNECTED.getStyleClass();
        } else if (!model.isCamLink()) {
            text = "Sin enlace UART con la cámara (revisa cables y que esté encendida)";
            icon = "bi-exclamation-circle";
            style = ConnectionState.ERROR.getStyleClass();
        } else {
            String ssid = model.getCamSsid();
            switch (model.getCamWifi()) {
                case "connected" -> {
                    text = "WiFi conectado a \"" + ssid + "\"";
                    icon = "bi-camera-video";
                    style = ConnectionState.CONNECTED.getStyleClass();
                }
                case "connecting" -> {
                    text = "Conectándose a \"" + ssid + "\"...";
                    icon = "bi-hourglass-split";
                    style = ConnectionState.CONNECTING.getStyleClass();
                }
                case "error" -> {
                    text = "No se conecta a \"" + ssid + "\": " + model.getCamError();
                    icon = "bi-exclamation-circle";
                    style = ConnectionState.ERROR.getStyleClass();
                }
                case "no_config" -> {
                    text = "Cámara enlazada, sin red WiFi guardada";
                    icon = "bi-wifi-off";
                    style = ConnectionState.CONNECTING.getStyleClass();
                }
                default -> {
                    text = "Cámara enlazada";
                    icon = "bi-camera-video";
                    style = ConnectionState.DISCONNECTED.getStyleClass();
                }
            }
        }
        camState.setText(text);
        camIcon.setIconLiteral(icon);
        for (ConnectionState s : ConnectionState.values()) camState.getStyleClass().remove(s.getStyleClass());
        camState.getStyleClass().add(style);

        String ip = model.getCamIp();
        boolean hasVideo = model.isConnected() && model.isCamLink() && ip != null && !ip.isBlank();
        camVideo.setText(hasVideo ? "Cámara en la red: " + ip + "  (ver video)" : "");
        camVideo.setVisible(hasVideo);
        camVideo.setManaged(hasVideo);
        if (ssidField.getText().isBlank() && model.getCamSsid() != null) ssidField.setText(model.getCamSsid());
    }

    private void sendWifi() {
        onSendCameraWifi.accept(ssidField.getText(), passwordField.getText());   // cámara (si hay ESP32) + nube
        passwordField.clear();     // no se queda escrita en la ventana
    }

    // ------------------------------------------------------------------ utilidades

    private Region footer() {
        Label message = new Label();
        message.textProperty().bind(model.messageProperty());
        message.getStyleClass().add("dialog-hint");
        message.setWrapText(true);
        Button close = new Button("Cerrar");
        close.setMinWidth(Region.USE_PREF_SIZE);
        close.setOnAction(e -> hide());
        Region spacer = new Region();
        HBox.setHgrow(spacer, Priority.ALWAYS);
        HBox box = new HBox(10, message, spacer, close);
        box.setAlignment(Pos.CENTER_LEFT);
        HBox.setHgrow(message, Priority.ALWAYS);
        return box;
    }

    private static VBox section(String icon, String title, javafx.scene.Node... children) {
        Label header = new Label(title, new FontIcon(icon));
        header.getStyleClass().add("dialog-section-title");
        VBox box = new VBox(10);
        box.getChildren().add(header);
        box.getChildren().addAll(children);
        box.getStyleClass().add("dialog-section");
        return box;
    }

    private static GridPane grid() {
        GridPane grid = new GridPane();
        grid.setHgap(10);
        grid.setVgap(8);
        javafx.scene.layout.ColumnConstraints label = new javafx.scene.layout.ColumnConstraints(80);
        javafx.scene.layout.ColumnConstraints field = new javafx.scene.layout.ColumnConstraints();
        field.setHgrow(Priority.ALWAYS);
        field.setFillWidth(true);
        grid.getColumnConstraints().addAll(label, field);
        return grid;
    }

    private static Label fieldLabel(String text) {
        Label label = new Label(text);
        label.getStyleClass().add("dialog-field-label");
        return label;
    }

    // ------------------------------------------------------------------ acciones

    public void setOnToggleConnection(Runnable action) { onToggleConnection = action; }

    public void setOnRefreshCamera(Runnable action) { onRefreshCamera = action; }

    public void setOnTestCamera(Runnable action) { onTestCamera = action; }

    public void setOnSendCameraWifi(BiConsumer<String, String> action) { onSendCameraWifi = action; }

    /** Muestra la ventana (o la trae al frente si ya estaba abierta). */
    public void open() {
        if (isShowing()) {
            toFront();
        } else {
            show();
            Window owner = getOwner();
            if (owner != null) {
                setX(owner.getX() + owner.getWidth() - getWidth() - 40);
                setY(owner.getY() + 70);
            }
        }
    }
}
