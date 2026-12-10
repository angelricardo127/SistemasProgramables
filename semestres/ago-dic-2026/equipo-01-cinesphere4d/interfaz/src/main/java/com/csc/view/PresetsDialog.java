/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/view/PresetsDialog.java
 * Objetivo:  Ventana "Presets": guardar la línea de tiempo y listar, cargar o borrar los presets de la PC y Firebase
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.view;

import com.csc.model.Preset;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Scene;
import javafx.scene.control.Button;
import javafx.scene.control.CheckBox;
import javafx.scene.control.Label;
import javafx.scene.control.ListCell;
import javafx.scene.control.ListView;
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

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * Ventana "Presets": guarda la línea de tiempo actual (asociada al video abierto o suelta) y muestra la lista
 * de presets guardados en la PC y en Firebase para cargarlos o borrarlos. La lógica la pone el controlador
 * (callbacks); esta clase solo muestra.
 */
public class PresetsDialog extends Stage {

    private final TextField nameField = new TextField();
    private final CheckBox videoCheck = new CheckBox();
    private final Button saveButton = new Button("Guardar", new FontIcon("bi-save"));
    private final ListView<Preset> list = new ListView<>();
    private final Button loadButton = new Button("Cargar", new FontIcon("bi-box-arrow-in-down"));
    private final Button deleteButton = new Button(null, new FontIcon("bi-trash"));
    private final Button refreshButton = new Button(null, new FontIcon("bi-arrow-clockwise"));
    private final Label storage = new Label();
    private final FontIcon storageIcon = new FontIcon("bi-cloud-slash");
    private final Label info = new Label();

    private File video;
    private String currentVideoKey;
    private BiConsumer<String, Boolean> onSave = (name, withVideo) -> { };
    private Consumer<Preset> onLoad = p -> { };
    private Consumer<Preset> onDelete = p -> { };
    private Runnable onRefresh = () -> { };

    public PresetsDialog(Window owner) {
        initOwner(owner);
        initStyle(StageStyle.UTILITY);
        setTitle("Presets de efectos");

        VBox root = new VBox(14, saveSection(), listSection());
        root.getStyleClass().add("connection-dialog");
        root.setPadding(new Insets(16));
        root.setPrefSize(460, 560);
        VBox.setVgrow(root.getChildren().get(1), Priority.ALWAYS);

        Scene scene = new Scene(root);
        if (owner != null && owner.getScene() != null) {
            scene.getStylesheets().addAll(owner.getScene().getStylesheets());
        }
        setScene(scene);
    }

    // ------------------------------------------------------------------ secciones

    private VBox saveSection() {
        nameField.setId("presetNameField");
        nameField.setPromptText("Nombre del preset");
        nameField.setOnAction(e -> save());
        videoCheck.setId("presetVideoCheck");
        videoCheck.setWrapText(true);
        videoCheck.setTooltip(new Tooltip("Asociado al video: se carga solo cada vez que abras ese mismo video"));
        saveButton.setId("presetSaveButton");
        saveButton.getStyleClass().add("accent-button");
        saveButton.setMaxWidth(Double.MAX_VALUE);
        saveButton.setOnAction(e -> save());

        GridPane grid = new GridPane();
        grid.setHgap(10);
        grid.setVgap(8);
        Label nameLabel = new Label("Nombre");
        nameLabel.getStyleClass().add("dialog-field-label");
        grid.addRow(0, nameLabel, nameField);
        GridPane.setHgrow(nameField, Priority.ALWAYS);

        storage.setGraphic(storageIcon);
        storage.setWrapText(true);
        storage.setMinHeight(Region.USE_PREF_SIZE);          // que se vea completo (ruta de la carpeta)
        storage.setMaxWidth(Double.MAX_VALUE);
        storage.getStyleClass().add("dialog-hint");
        storage.setId("presetStorageLabel");

        return section("bi-save", "Guardar la línea de tiempo", grid, videoCheck, saveButton, storage);
    }

    private VBox listSection() {
        list.setId("presetList");
        list.setPlaceholder(new Label("Todavía no hay presets guardados"));
        list.setCellFactory(v -> new PresetCell());
        list.setOnMouseClicked(e -> {
            if (e.getClickCount() == 2 && list.getSelectionModel().getSelectedItem() != null) load();
        });
        VBox.setVgrow(list, Priority.ALWAYS);

        loadButton.setId("presetLoadButton");
        loadButton.getStyleClass().add("accent-button");
        loadButton.setOnAction(e -> load());
        deleteButton.setId("presetDeleteButton");
        deleteButton.getStyleClass().add("icon-button");
        deleteButton.setTooltip(new Tooltip("Borrar el preset (de la PC y de Firebase)"));
        deleteButton.setOnAction(e -> {
            Preset p = list.getSelectionModel().getSelectedItem();
            if (p != null) onDelete.accept(p);
        });
        refreshButton.getStyleClass().add("icon-button");
        refreshButton.setTooltip(new Tooltip("Volver a leer la lista (PC y Firebase)"));
        refreshButton.setOnAction(e -> onRefresh.run());
        loadButton.disableProperty().bind(list.getSelectionModel().selectedItemProperty().isNull());
        deleteButton.disableProperty().bind(list.getSelectionModel().selectedItemProperty().isNull());

        info.getStyleClass().add("dialog-hint");
        info.setWrapText(true);
        info.setText("Doble clic o \"Cargar\" reemplaza los bloques de la línea de tiempo.");

        Region spacer = new Region();
        HBox.setHgrow(spacer, Priority.ALWAYS);
        HBox buttons = new HBox(8, refreshButton, deleteButton, spacer, loadButton);
        buttons.setAlignment(Pos.CENTER_LEFT);
        VBox box = section("bi-collection", "Presets guardados", list, info, buttons);
        VBox.setVgrow(box, Priority.ALWAYS);
        return box;
    }

    private static VBox section(String icon, String title, javafx.scene.Node... content) {
        Label header = new Label(title, new FontIcon(icon));
        header.getStyleClass().add("dialog-section-title");
        VBox box = new VBox(10, header);
        box.getChildren().addAll(content);
        box.getStyleClass().add("dialog-section");
        box.setPadding(new Insets(12));
        return box;
    }

    private void save() {
        String name = nameField.getText() == null ? "" : nameField.getText().trim();
        if (name.isEmpty()) {
            info.setText("Escribe un nombre para el preset");
            nameField.requestFocus();
            return;
        }
        onSave.accept(name, video != null && videoCheck.isSelected());
    }

    private void load() {
        Preset p = list.getSelectionModel().getSelectedItem();
        if (p != null) onLoad.accept(p);
    }

    // ------------------------------------------------------------------ datos

    /** Abre la ventana con el video actual (o null) para la opción "asociar al video". */
    public void open(File video) {
        this.video = video;
        currentVideoKey = video == null ? null : Preset.videoKey(video);
        videoCheck.setDisable(video == null);
        videoCheck.setSelected(video != null);
        videoCheck.setText(video == null ? "Asociar al video (no hay video abierto: se guarda suelto)"
                : "Asociar a \"" + video.getName() + "\" (se carga sola al abrirlo)");
        if (nameField.getText() == null || nameField.getText().isBlank()) {
            nameField.setText(video == null ? "" : video.getName().replaceFirst("\\.[^.]+$", ""));
        }
        list.refresh();
        show();
        toFront();
    }

    public void setPresets(List<Preset> presets) {
        Preset selected = list.getSelectionModel().getSelectedItem();
        list.getItems().setAll(presets);
        if (selected != null) {
            presets.stream().filter(p -> p.getId().equals(selected.getId())).findFirst()
                    .ifPresent(p -> list.getSelectionModel().select(p));
        }
    }

    public void setStorage(String text, boolean cloud) {
        storage.setText(text);
        storageIcon.setIconLiteral(cloud ? "bi-cloud-check" : "bi-cloud-slash");
    }

    public void setInfo(String text) { info.setText(text); }

    public void setOnSave(BiConsumer<String, Boolean> onSave) { this.onSave = onSave; }
    public void setOnLoad(Consumer<Preset> onLoad) { this.onLoad = onLoad; }
    public void setOnDelete(Consumer<Preset> onDelete) { this.onDelete = onDelete; }
    public void setOnRefresh(Runnable onRefresh) { this.onRefresh = onRefresh; }

    /** Celda: nombre y, debajo, video (o "sin video"), bloques, fecha y dónde está guardado. */
    private final class PresetCell extends ListCell<Preset> {
        private final SimpleDateFormat date = new SimpleDateFormat("dd/MM/yyyy HH:mm");

        @Override
        protected void updateItem(Preset p, boolean empty) {
            super.updateItem(p, empty);
            if (empty || p == null) {
                setText(null);
                setGraphic(null);
                return;
            }
            boolean thisVideo = p.hasVideo() && p.getVideoKey().equals(currentVideoKey);
            Label name = new Label(p.getName() + (thisVideo ? "  · video abierto" : ""));
            name.setStyle("-fx-font-weight: bold;");
            Label details = new Label((p.hasVideo() ? "Video: " + p.getVideoName() : "Sin video")
                    + " · " + p.getBlocks().size() + " bloques · " + date.format(new Date(p.getUpdated()))
                    + " · " + p.getLocation());
            details.getStyleClass().add("dialog-hint");
            VBox text = new VBox(2, name, details);
            FontIcon icon = new FontIcon(p.hasVideo() ? "bi-film" : "bi-bookmark-star");
            HBox row = new HBox(10, icon, text);
            row.setAlignment(Pos.CENTER_LEFT);
            setText(null);
            setGraphic(row);
        }
    }
}
