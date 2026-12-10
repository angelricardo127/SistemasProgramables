/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/controller/MainController.java
 * Objetivo:  Controlador de la ventana principal: une los modelos (línea de tiempo, conexión) con las vistas y el ESP32
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.controller;

import com.csc.model.ActuatorSimulator;
import com.csc.model.ConnectionModel;
import com.csc.model.ConnectionState;
import com.csc.model.Preset;
import com.csc.model.TimelineModel;
import com.csc.service.CameraViewer;
import com.csc.service.CloudStore;
import com.csc.view.ActuatorView;
import com.csc.view.CameraWindow;
import com.csc.view.ConnectionDialog;
import com.csc.view.EffectInspector;
import com.csc.view.EffectPalette;
import com.csc.view.PresetsDialog;
import com.csc.view.TimelineView;
import com.csc.view.VideoPlayerView;
import javafx.application.Platform;
import javafx.beans.binding.Bindings;
import javafx.fxml.FXML;
import javafx.scene.Cursor;
import javafx.scene.control.Button;
import javafx.scene.control.CheckBox;
import javafx.scene.control.Label;
import javafx.stage.FileChooser;
import org.kordamp.ikonli.javafx.FontIcon;

import java.io.File;

/**
 * Controlador de la ventana principal (main-view.fxml).
 * Conecta los modelos (línea de tiempo y conexión) con las vistas
 * (reproductor, línea de tiempo, paleta, propiedades) y con el ESP32.
 */
public class MainController {

    @FXML private EffectPalette palette;
    @FXML private VideoPlayerView player;
    @FXML private TimelineView timeline;
    @FXML private EffectInspector inspector;
    @FXML private ActuatorView actuatorView;
    @FXML private Label statusLabel;
    @FXML private Label blockCountLabel;

    @FXML private Label connectionStateLabel;
    @FXML private FontIcon connectionIcon;
    @FXML private Label connectionMessageLabel;
    @FXML private Button connectionButton;
    @FXML private Button uploadButton;
    @FXML private Button runButton;
    @FXML private Button stopButton;
    @FXML private CheckBox syncCheck;

    private final TimelineModel timelineModel = new TimelineModel();
    private final ConnectionModel connectionModel = new ConnectionModel();
    private ConnectionController connection;
    private ConnectionDialog connectionDialog;
    private CameraWindow cameraWindow;
    /** Programa de IA de la cámara, compartido por la ventana Cámara y la IA automática. */
    private final CameraViewer cameraViewer = new CameraViewer();
    private AiAutomation aiAutomation;
    /** Presets, historial de la IA y eventos: en la PC y, si está configurado, en Firebase. */
    private final CloudStore store = new CloudStore();
    private PresetsDialog presetsDialog;

    @FXML
    private void initialize() {
        connection = new ConnectionController(connectionModel, timelineModel);
        aiAutomation = new AiAutomation(timelineModel, connectionModel, connection, cameraViewer,
                () -> player.isPlaying());
        timeline.setModel(timelineModel);
        connection.setStore(store);
        aiAutomation.setHistory(store, player::getFile);

        initTimelineAndPlayer();
        initInspector();
        initConnectionBar();

        statusLabel.textProperty().bind(Bindings.concat("Video: ", player.fileNameProperty()));
        blockCountLabel.textProperty().bind(Bindings.size(timelineModel.getBlocks()).asString("%d bloques"));
    }

    private void initTimelineAndPlayer() {
        // Doble clic en la paleta: añade el bloque en la posición del cursor
        palette.setOnQuickAdd(type -> timelineModel.addBlock(type,
                timeline.snap(timelineModel.getPlayheadTime()), TimelineModel.DEFAULT_BLOCK_DURATION));

        // Reproductor -> modelo
        player.durationProperty().addListener((o, ov, nv) -> {
            if (nv.doubleValue() > 0) {
                timelineModel.setTotalDuration(nv.doubleValue());
                timeline.fitToView();
            }
        });
        player.currentTimeProperty().addListener((o, ov, nv) -> {
            timelineModel.setPlayheadTime(nv.doubleValue());
            // Un salto mientras se reproduce = el usuario buscó otro punto: re-sincroniza el ESP32
            if (player.isPlaying() && Math.abs(nv.doubleValue() - ov.doubleValue()) > 0.75 && syncEnabled()) {
                connection.play(nv.doubleValue());
            }
        });

        // Reproducción del video -> ESP32
        player.playingProperty().addListener((o, wasPlaying, isPlaying) -> {
            if (!syncEnabled()) return;
            if (isPlaying) connection.play(player.currentTimeProperty().get());
            else connection.pause();
        });

        // Línea de tiempo -> reproductor
        timeline.setOnSeek(player::seek);

        // Al abrir un video (botón o arrastrando) se carga solo su preset, si tiene
        player.fileProperty().addListener((o, ov, file) -> {
            if (file != null) loadPresetForVideo(file);
        });
    }

    private void initInspector() {
        inspector.setModel(timelineModel);
        inspector.setAiScentGap(aiAutomation.scentGapProperty());
        timelineModel.selectedProperty().addListener((o, ov, block) ->
                inspector.setBlock(block, timelineModel.getTotalDuration()));
        timelineModel.totalDurationProperty().addListener((o, ov, nv) ->
                inspector.setBlock(timelineModel.getSelected(), nv.doubleValue()));
        inspector.setOnDelete(timelineModel::removeBlock);
        inspector.setOnTest(block -> {
            if (block.getType().isAutomatic()) {          // bloque IA: la IA decide lo que dura el bloque
                aiAutomation.test(block.getDuration());
                return;
            }
            connection.test(block);
            actuatorView.showTest(block);
        });
        // Vista en vivo: lo que el ESP32 debería estar haciendo en la posición del cursor
        actuatorView.setSource(() -> ActuatorSimulator.at(timelineModel.getBlocks(), timelineModel.getPlayheadTime()));
        // Con el ESP32 conectado se ve la posición real (al conectar: dónde se quedaron el motor y el servo)
        actuatorView.setDeviceSource(connectionModel::getDeviceState);
    }

    private void initConnectionBar() {
        // Medio, dirección, PIN y red de la cámara viven en la ventana flotante "Conexión"
        connectionModel.transportProperty().addListener((o, ov, nv) -> showConnectionState(connectionModel.getState()));
        syncCheck.selectedProperty().bindBidirectional(connectionModel.syncWithVideoProperty());
        connectionMessageLabel.textProperty().bind(connectionModel.messageProperty());

        connectionModel.stateProperty().addListener((o, ov, state) -> showConnectionState(state));
        showConnectionState(connectionModel.getState());

        var notConnected = Bindings.createBooleanBinding(
                () -> connectionModel.getState() != ConnectionState.CONNECTED, connectionModel.stateProperty());
        uploadButton.disableProperty().bind(notConnected);
        runButton.disableProperty().bind(notConnected);
        stopButton.disableProperty().bind(notConnected);
        // Clic en el estado de la conexión: abre la ventana de conexión
        connectionStateLabel.setOnMouseClicked(e -> openConnectionDialog());
        connectionStateLabel.setCursor(Cursor.HAND);
    }

    /** Ventana "Cámara": video de la ESP32-CAM con la escena que detecta la IA y su porcentaje. */
    public CameraWindow openCameraWindow() {
        if (cameraWindow == null) {
            cameraWindow = new CameraWindow(player.getScene().getWindow(), cameraViewer, connectionModel::getCamIp);
        }
        cameraWindow.open();
        return cameraWindow;
    }

    /** Ventana flotante con la conexión del ESP32 y la red de la cámara (se crea la primera vez). */
    public ConnectionDialog openConnectionDialog() {
        if (connectionDialog == null) {
            connectionDialog = new ConnectionDialog(player.getScene().getWindow(), connectionModel);
            connectionDialog.setOnToggleConnection(connection::toggleConnection);
            connectionDialog.setOnRefreshCamera(connection::refreshCamera);
            connectionDialog.setOnSendCameraWifi(this::connectNetwork);
            connectionDialog.setOnTestCloud(this::testCloud);
            connectionDialog.setOnTestCamera(this::openCameraWindow);
        }
        connectionDialog.open();
        testCloud();
        return connectionDialog;
    }

    /** Botón "Conectar" de la sección de red: manda la red a la cámara (si hay ESP32) y prueba Firebase. */
    private void connectNetwork(String ssid, String password) {
        if (connectionModel.isConnected()) {
            connection.sendCameraWifi(ssid, password);
        } else {
            connectionModel.setMessage("ESP32 sin conectar: la red no se mandó a la cámara (conéctalo y vuelve a "
                    + "dar Conectar). Probando la nube...");
        }
        testCloud();
    }

    /** Prueba la conexión con Firebase y la muestra en la ventana Conexión. */
    private void testCloud() {
        if (connectionDialog == null) return;
        connectionDialog.setCloudState("Firebase: probando...", false, true);
        store.testConnection().whenComplete((msg, error) -> Platform.runLater(() -> {
            Throwable cause = error != null && error.getCause() != null ? error.getCause() : error;
            connectionDialog.setCloudState(error == null ? msg : "Sin nube: " + cause.getMessage()
                    + " (se guarda solo en la PC)", error == null, false);
        }));
    }

    // ------------------------------------------------------------------ presets

    /** Busca (PC y Firebase) el preset asociado a este video y lo carga. */
    private void loadPresetForVideo(File file) {
        String key = Preset.videoKey(file);
        store.findForVideo(key).whenComplete((preset, error) -> Platform.runLater(() -> {
            if (!file.equals(player.getFile())) return;               // ya se abrió otro video
            if (preset == null) {
                connectionModel.setMessage(error != null ? "No se pudo buscar el preset: " + error.getMessage()
                        : "\"" + file.getName() + "\" no tiene preset: arma los efectos y usa Guardar");
                return;
            }
            preset.applyTo(timelineModel, player.durationProperty().get() > 0);
            timeline.fitToView();
            connectionModel.setMessage("Se cargó el preset de este video: \"" + preset.getName() + "\" ("
                    + timelineModel.getBlocks().size() + " bloques)");
        }));
    }

    /** Ventana de presets (guardar la línea de tiempo y elegir uno de la lista). */
    public PresetsDialog openPresetsDialog() {
        if (presetsDialog == null) {
            presetsDialog = new PresetsDialog(player.getScene().getWindow());
            presetsDialog.setOnSave(this::savePreset);
            presetsDialog.setOnLoad(this::loadPreset);
            presetsDialog.setOnDelete(p -> store.deletePreset(p).whenComplete((msg, error) -> Platform.runLater(() -> {
                presetsDialog.setInfo(error != null ? "Error: " + error.getMessage() : msg);
                refreshPresets();
            })));
            presetsDialog.setOnRefresh(this::refreshPresets);
        }
        presetsDialog.open(player.getFile());
        refreshPresets();
        return presetsDialog;
    }

    private void savePreset(String name, boolean withVideo) {
        Preset preset = Preset.fromTimeline(timelineModel, name, withVideo ? player.getFile() : null);
        presetsDialog.setInfo("Guardando...");
        store.savePreset(preset).whenComplete((msg, error) -> Platform.runLater(() -> {
            String text = error != null ? "Error al guardar: " + error.getMessage() : msg;
            presetsDialog.setInfo(text);
            connectionModel.setMessage(text);
            refreshPresets();
        }));
    }

    private void loadPreset(Preset preset) {
        preset.applyTo(timelineModel, player.durationProperty().get() > 0);
        timeline.fitToView();
        String text = "Preset \"" + preset.getName() + "\" cargado (" + timelineModel.getBlocks().size() + " bloques)";
        presetsDialog.setInfo(text);
        connectionModel.setMessage(text);
    }

    private void refreshPresets() {
        presetsDialog.setStorage("Leyendo presets...", store.cloudEnabled());
        store.listPresets().whenComplete((list, error) -> Platform.runLater(() -> {
            if (list != null) presetsDialog.setPresets(list);
            presetsDialog.setStorage(error != null ? "Error: " + error.getMessage()
                    : store.describe() + "\nCopia en la PC: " + store.localFolder(), store.cloudEnabled());
        }));
    }

    /** Cierra la conexión con el ESP32 (se llama al cerrar la ventana). */
    public void shutdown() {
        if (presetsDialog != null) presetsDialog.hide();
        if (connectionDialog != null) connectionDialog.hide();
        if (cameraWindow != null) cameraWindow.hide();
        if (aiAutomation != null) aiAutomation.stop();
        cameraViewer.shutdown();                            // cierra también el programa de IA
        connection.shutdown();
        store.shutdown();                                   // termina de subir lo pendiente
    }

    private void showConnectionState(ConnectionState state) {
        connectionStateLabel.setText(state.getLabel());
        connectionIcon.setIconLiteral(state == ConnectionState.CONNECTED
                ? connectionModel.getTransport().getConnectedIcon() : state.getIconLiteral());
        for (ConnectionState s : ConnectionState.values()) {
            connectionStateLabel.getStyleClass().remove(s.getStyleClass());
        }
        connectionStateLabel.getStyleClass().add(state.getStyleClass());
    }

    private boolean syncEnabled() {
        return connectionModel.isSyncWithVideo() && connectionModel.isConnected();
    }

    // ------------------------------------------------------------------ acciones del FXML

    @FXML
    private void onOpenConnection() {
        openConnectionDialog();
    }

    @FXML
    private void onUploadSequence() {
        connection.uploadSequence();
    }

    @FXML
    private void onRunFromPlayhead() {
        connection.play(timelineModel.getPlayheadTime());
    }

    @FXML
    private void onStopAll() {
        aiAutomation.cancelTest();
        connection.stopAll();
    }

    @FXML
    private void onOpenVideo() {
        FileChooser chooser = new FileChooser();
        chooser.setTitle("Abrir video");
        chooser.getExtensionFilters().addAll(
                new FileChooser.ExtensionFilter("Video compatible (MP4, M4V, FLV, HLS)",
                        "*.mp4", "*.m4v", "*.flv", "*.fxm", "*.m3u8"),
                new FileChooser.ExtensionFilter("Todos los archivos", "*.*"));
        File file = chooser.showOpenDialog(player.getScene().getWindow());
        if (file != null) player.openFile(file);
    }

    @FXML
    private void onSave() {
        openPresetsDialog();
    }
}
