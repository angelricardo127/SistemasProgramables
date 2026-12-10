/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/view/EffectInspector.java
 * Objetivo:  Panel "Propiedades": editar inicio, duración y parámetro del bloque seleccionado
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.view;

import com.csc.model.ActuatorSimulator;
import com.csc.model.EffectBlock;
import com.csc.model.EffectType;
import com.csc.model.TimelineModel;
import javafx.beans.property.BooleanProperty;
import javafx.beans.property.DoubleProperty;
import javafx.beans.property.ObjectProperty;
import javafx.beans.value.ChangeListener;
import javafx.geometry.Pos;
import javafx.scene.control.Button;
import javafx.scene.control.CheckBox;
import javafx.scene.control.Label;
import javafx.scene.control.Slider;
import javafx.scene.control.Spinner;
import javafx.scene.control.SpinnerValueFactory;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.StackPane;
import javafx.scene.layout.VBox;
import javafx.util.StringConverter;
import org.kordamp.ikonli.javafx.FontIcon;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.Consumer;
import java.util.function.DoubleConsumer;

/**
 * Panel derecho "Propiedades": edita el bloque seleccionado
 * (inicio, duración, su parámetro: potencia 0-100 % o ángulo 0-180°, y cuánto gira el motor).
 */
public class EffectInspector extends VBox {

    private final VBox form = new VBox(14);
    private final VBox emptyState;
    private final List<Runnable> unbinders = new ArrayList<>();
    // Referencias fuertes a los adaptadores Double <-> Object (las bindings bidireccionales son débiles)
    private final List<Object> keepAlive = new ArrayList<>();

    private EffectBlock block;
    private TimelineModel model;
    private double totalDuration = 60;
    private Consumer<EffectBlock> onTest;
    private Consumer<EffectBlock> onDelete;
    /** Casilla "esperar 90 s entre olores" de los bloques IA (la guarda AiAutomation). */
    private BooleanProperty aiScentGap;

    public EffectInspector() {
        getStyleClass().add("effect-inspector");
        setSpacing(12);

        Label title = new Label("Propiedades");
        title.getStyleClass().add("panel-title");

        FontIcon emptyIcon = new FontIcon("bi-cursor");
        emptyIcon.getStyleClass().add("inspector-empty-icon");
        Label emptyText = new Label("Selecciona un bloque de la línea de tiempo para configurarlo");
        emptyText.getStyleClass().add("panel-subtitle");
        emptyText.setWrapText(true);
        emptyText.setAlignment(Pos.CENTER);
        emptyState = new VBox(10, emptyIcon, emptyText);
        emptyState.setAlignment(Pos.CENTER);
        emptyState.getStyleClass().add("inspector-empty");

        getChildren().addAll(title, emptyState, form);
        showEmpty(true);
    }

    /** Muestra un bloque (o nada si es {@code null}). La duración total limita los campos de tiempo. */
    public void setBlock(EffectBlock newBlock, double totalDuration) {
        unbinders.forEach(Runnable::run);
        unbinders.clear();
        keepAlive.clear();
        form.getChildren().clear();
        this.block = newBlock;
        this.totalDuration = totalDuration;
        if (newBlock == null) {
            showEmpty(true);
            return;
        }
        showEmpty(false);
        buildForm(newBlock);
    }

    public EffectBlock getBlock() { return block; }

    /** Modelo que valida los cambios de inicio/duración (evita solapes). */
    public void setModel(TimelineModel model) { this.model = model; }

    /** Opción de la IA automática que se muestra en los bloques IA. */
    public void setAiScentGap(BooleanProperty scentGap) { this.aiScentGap = scentGap; }

    private void showEmpty(boolean empty) {
        emptyState.setVisible(empty);
        emptyState.setManaged(empty);
        form.setVisible(!empty);
        form.setManaged(!empty);
    }

    private void buildForm(EffectBlock b) {
        EffectType type = b.getType();

        // Cabecera con el tipo de efecto
        FontIcon icon = new FontIcon(type.getIconLiteral());
        StackPane iconBox = new StackPane(icon);
        iconBox.getStyleClass().add("palette-item-icon");
        Label name = new Label(type.getLabel());
        name.getStyleClass().add("palette-item-title");
        Label desc = new Label(type.getDescription());
        desc.getStyleClass().add("palette-item-desc");
        desc.setWrapText(true);
        VBox texts = new VBox(2, name, desc);
        HBox.setHgrow(texts, Priority.ALWAYS);
        HBox header = new HBox(10, iconBox, texts);
        header.setAlignment(Pos.CENTER_LEFT);
        header.getStyleClass().addAll("inspector-header", type.getStyleClass());
        form.getChildren().add(header);

        // Tiempo
        // Inicio y duración pasan por el modelo: sin solapes y con la duración mínima del tipo
        form.getChildren().add(field("Inicio (s)", "bi-stopwatch",
                timeSpinner(b.startProperty(), 0, totalDuration, v -> {
                    if (model != null) model.moveBlock(b, v); else b.setStart(v);
                })));
        Label minHint = new Label(String.format(Locale.ROOT, "Mínimo %.1f s para este dispositivo", type.getMinDuration()));
        minHint.getStyleClass().add("panel-subtitle");
        form.getChildren().add(new VBox(4, field("Duración (s)", "bi-hourglass-split",
                timeSpinner(b.durationProperty(), type.getMinDuration(), totalDuration, v -> {
                    if (model != null) model.setBlockDuration(b, v); else b.setDuration(Math.max(v, type.getMinDuration()));
                })), minHint));

        // Parámetro (potencia / ángulo)
        if (type.hasParam()) {
            form.getChildren().add(paramEditor(b, type.getParam()));
        }
        // Hasta dónde lleva el motor paso a paso
        if (type.movesStepper()) {
            form.getChildren().add(stepperEditor(b));
        }

        // Bloque de IA: explica las reglas en lugar de "Probar"
        if (type.isAutomatic()) {
            Label rules = new Label("""
                    Mientras el video pasa por este bloque, la IA analiza sus cuadros y decide sola:
                    • Cítrico → difusor 1 (máx. 5 s)
                    • Mar → difusor 2 (máx. 5 s)
                    • Humo / viento → difusores 3 y 4 + ventiladores y motor
                    Con la casilla marcada, los olores (cítrico y mar) esperan al menos 90 s entre uno y otro
                    para no mezclarse. "Probar" usa la cámara y no espera.""");
            rules.getStyleClass().add("panel-subtitle");
            rules.setWrapText(true);
            // Probar: la IA activa los efectos lo que dura el bloque (sin la espera entre olores)
            Button testAi = new Button("Probar IA en el ESP32", new FontIcon("bi-lightning-charge-fill"));
            testAi.getStyleClass().add("accent-button");
            testAi.setMaxWidth(Double.MAX_VALUE);
            testAi.setOnAction(e -> { if (onTest != null) onTest.accept(b); });
            Button delete = new Button("Eliminar bloque", new FontIcon("bi-trash"));
            delete.getStyleClass().add("danger-button");
            delete.setMaxWidth(Double.MAX_VALUE);
            delete.setOnAction(e -> { if (onDelete != null) onDelete.accept(b); });
            form.getChildren().add(rules);
            if (aiScentGap != null) {
                CheckBox gap = new CheckBox("Esperar 90 s entre olores");
                gap.selectedProperty().bindBidirectional(aiScentGap);
                unbinders.add(() -> gap.selectedProperty().unbindBidirectional(aiScentGap));
                form.getChildren().add(gap);
            }
            form.getChildren().addAll(testAi, delete);
            return;
        }

        // Acciones
        Button test = new Button("Probar en el ESP32", new FontIcon("bi-lightning-charge-fill"));
        test.getStyleClass().add("accent-button");
        test.setMaxWidth(Double.MAX_VALUE);
        test.setOnAction(e -> { if (onTest != null) onTest.accept(b); });

        Button delete = new Button("Eliminar bloque", new FontIcon("bi-trash"));
        delete.getStyleClass().add("danger-button");
        delete.setMaxWidth(Double.MAX_VALUE);
        delete.setOnAction(e -> { if (onDelete != null) onDelete.accept(b); });

        Region spacer = new Region();
        spacer.setMinHeight(6);
        form.getChildren().addAll(spacer, test, delete);
    }

    private VBox paramEditor(EffectBlock b, EffectType.Param param) {
        Slider slider = new Slider(param.getMin(), param.getMax(), b.getValue());
        slider.getStyleClass().add("param-slider");
        slider.setShowTickMarks(true);
        slider.setMajorTickUnit(param == EffectType.Param.SERVO_ANGLE ? 45 : 25);
        slider.setMinorTickCount(param == EffectType.Param.SERVO_ANGLE ? 2 : 4);
        slider.setBlockIncrement(1);
        HBox.setHgrow(slider, Priority.ALWAYS);

        // El slider redondea a enteros
        slider.valueProperty().addListener((o, ov, nv) -> {
            double rounded = Math.round(nv.doubleValue());
            if (rounded != nv.doubleValue()) slider.setValue(rounded);
        });
        slider.valueProperty().bindBidirectional(b.valueProperty());
        unbinders.add(() -> slider.valueProperty().unbindBidirectional(b.valueProperty()));

        Spinner<Double> spinner = doubleSpinner(b.valueProperty().asObject(), param.getMin(), param.getMax(), 1);
        spinner.setPrefWidth(84);

        HBox row = new HBox(10, slider, spinner);
        row.setAlignment(Pos.CENTER_LEFT);

        Label scale = new Label(param.format(param.getMin()) + "  ·  " + param.format(param.getMax()));
        scale.getStyleClass().add("inspector-scale");

        FontIcon icon = new FontIcon(param.getIconLiteral());
        Label label = new Label(param.getLabel() + " (" + param.getUnit() + ")", icon);
        label.getStyleClass().add("inspector-label");

        VBox box = new VBox(6, label, row, scale);
        box.getStyleClass().add("inspector-param");
        return box;
    }

    /**
     * Recorrido del motor paso a paso: de 0 a STEPPER_LIMIT_DEG grados en la dirección del bloque (izq → der o
     * der → izq). Debajo explica desde dónde empieza, dónde termina y si le alcanza el tiempo.
     */
    private VBox stepperEditor(EffectBlock b) {
        double lim = EffectType.STEPPER_LIMIT_DEG;
        boolean right = b.getType().stepperSign() > 0;
        Slider slider = new Slider(0, b.getMaxTravel(), b.getTravel());
        slider.getStyleClass().add("param-slider");
        slider.setShowTickMarks(true);
        slider.setMajorTickUnit(lim / 4);
        slider.setMinorTickCount(1);
        slider.setBlockIncrement(5);
        HBox.setHgrow(slider, Priority.ALWAYS);
        slider.valueProperty().addListener((o, ov, nv) -> {
            double rounded = Math.round(nv.doubleValue());
            if (rounded != nv.doubleValue()) slider.setValue(rounded);
        });
        slider.valueProperty().bindBidirectional(b.travelProperty());
        unbinders.add(() -> slider.valueProperty().unbindBidirectional(b.travelProperty()));

        Spinner<Double> spinner = doubleSpinner(b.travelProperty().asObject(), 0, lim, 5);
        spinner.setPrefWidth(84);
        HBox row = new HBox(10, slider, spinner);
        row.setAlignment(Pos.CENTER_LEFT);

        // Atajos (los que no alcanza a girar en la duración del bloque quedan desactivados)
        HBox presets = new HBox(6);
        java.util.List<Button> presetButtons = new java.util.ArrayList<>();
        for (double v : new double[]{0, lim / 4, lim / 2, lim * 3 / 4, lim}) {
            long r = Math.round(v);
            Button p = new Button(r + "°");
            p.getStyleClass().add("stepper-preset");
            p.setMaxWidth(Double.MAX_VALUE);
            p.setMinWidth(0);
            HBox.setHgrow(p, Priority.ALWAYS);
            p.setOnAction(e -> b.setTravel(v));
            presets.getChildren().add(p);
            presetButtons.add(p);
            p.setUserData(v);
        }

        Label scale = new Label();
        scale.getStyleClass().add("inspector-scale");
        scale.setWrapText(true);
        scale.setMinHeight(Region.USE_PREF_SIZE);

        Label hint = new Label();
        hint.setWrapText(true);
        hint.setMinHeight(Region.USE_PREF_SIZE);
        hint.getStyleClass().add("stepper-hint");
        Runnable refresh = () -> {
            // Lo más que alcanza a girar este bloque baja con su duración
            double max = b.getMaxTravel();
            slider.setMax(Math.max(1, max));
            if (spinner.getValueFactory() instanceof SpinnerValueFactory.DoubleSpinnerValueFactory f) f.setMax(max);
            for (Button p : presetButtons) p.setDisable((Double) p.getUserData() > max + 0.5);
            scale.setText(max >= lim
                    ? String.format(Locale.ROOT, "0 a %d° hacia la %s (de punta a punta son %d°; se estaciona en la izquierda)",
                            Math.round(lim), right ? "derecha" : "izquierda", Math.round(lim))
                    : String.format(Locale.ROOT, "0 a %d° hacia la %s: es el máximo para %.1f s (%d° por segundo). "
                            + "Alarga el bloque para girar más (%d° necesitan %.1f s).",
                            Math.round(max), right ? "derecha" : "izquierda", b.getDuration(),
                            Math.round(EffectType.STEPPER_TRAVEL_DEG_PER_S), Math.round(lim),
                            lim / EffectType.STEPPER_TRAVEL_DEG_PER_S));
            double from = model == null ? 0 : ActuatorSimulator.positionBefore(model.getBlocks(), b);
            ActuatorSimulator.Move m = ActuatorSimulator.move(b, from);
            String where = String.format(Locale.ROOT, "Empieza en %d° y termina en %d° (0° = punta izquierda). ",
                    Math.round(from), Math.round(m.to()));
            hint.getStyleClass().removeAll("stepper-hint-warn");
            if (b.getTravel() >= 0.5 && m.distance() + 0.5 < b.getTravel()) {
                hint.setText(where + String.format(Locale.ROOT,
                        "La punta %s lo deja girar solo %d°.", right ? "derecha" : "izquierda", Math.round(m.distance())));
                hint.getStyleClass().add("stepper-hint-warn");
            } else if (m.distance() < 0.5) {
                hint.setText(where + "El motor no se mueve (solo soplan los ventiladores).");
            } else if (m.overruns(b.getDuration())) {
                hint.setText(where + String.format(Locale.ROOT,
                        "A velocidad máxima tarda %.1f s, más que el bloque (%.1f s).", m.time(), b.getDuration()));
                hint.getStyleClass().add("stepper-hint-warn");
            } else {
                hint.setText(where + String.format(Locale.ROOT, "Gira %d° en %.1f s.",
                        Math.round(m.distance()), b.getDuration()));
            }
        };
        refresh.run();
        javafx.beans.InvalidationListener onChange = o -> refresh.run();
        b.travelProperty().addListener(onChange);
        b.startProperty().addListener(onChange);
        b.durationProperty().addListener(onChange);
        unbinders.add(() -> {
            b.travelProperty().removeListener(onChange);
            b.startProperty().removeListener(onChange);
            b.durationProperty().removeListener(onChange);
        });
        if (model != null) {
            model.getBlocks().addListener(onChange);
            unbinders.add(() -> model.getBlocks().removeListener(onChange));
        }

        Label label = new Label("Recorrido del motor (°)", new FontIcon(right ? "bi-arrow-clockwise" : "bi-arrow-counterclockwise"));
        label.getStyleClass().add("inspector-label");
        VBox box = new VBox(6, label, row, presets, scale, hint);
        box.getStyleClass().add("inspector-param");
        return box;
    }

    /**
     * Spinner de tiempo que no escribe directamente en la propiedad: pasa el valor
     * por {@code apply} (que puede corregirlo) y luego muestra el valor real.
     */
    private Spinner<Double> timeSpinner(DoubleProperty target, double min, double max, DoubleConsumer apply) {
        SpinnerValueFactory.DoubleSpinnerValueFactory factory =
                new SpinnerValueFactory.DoubleSpinnerValueFactory(min, max, target.get(), 0.1);
        factory.setConverter(new StringConverter<>() {
            @Override public String toString(Double v) {
                return v == null ? "" : String.format(Locale.ROOT, "%.2f", v);
            }
            @Override public Double fromString(String s) {
                try {
                    return Double.parseDouble(s.trim().replace(',', '.'));
                } catch (NumberFormatException ex) {
                    return factory.getValue();
                }
            }
        });
        boolean[] syncing = {false};
        factory.valueProperty().addListener((o, ov, nv) -> {
            if (syncing[0] || nv == null) return;
            apply.accept(nv);
            syncing[0] = true;
            factory.setValue(target.get());   // refleja la corrección del modelo
            syncing[0] = false;
        });
        ChangeListener<Number> fromModel = (o, ov, nv) -> {
            syncing[0] = true;
            factory.setValue(nv.doubleValue());
            syncing[0] = false;
        };
        target.addListener(fromModel);
        unbinders.add(() -> target.removeListener(fromModel));

        Spinner<Double> spinner = new Spinner<>(factory);
        spinner.setEditable(true);
        spinner.setMaxWidth(Double.MAX_VALUE);
        spinner.focusedProperty().addListener((o, was, is) -> {
            if (!is) {
                factory.setValue(factory.getConverter().fromString(spinner.getEditor().getText()));
                spinner.getEditor().setText(factory.getConverter().toString(factory.getValue()));
            }
        });
        return spinner;
    }

    private Spinner<Double> doubleSpinner(ObjectProperty<Double> target, double min, double max, double step) {
        keepAlive.add(target);
        SpinnerValueFactory.DoubleSpinnerValueFactory factory =
                new SpinnerValueFactory.DoubleSpinnerValueFactory(min, max, target.get(), step);
        boolean integer = step >= 1;
        factory.setConverter(new StringConverter<>() {
            @Override public String toString(Double v) {
                if (v == null) return "";
                return integer ? String.valueOf(Math.round(v)) : String.format(Locale.ROOT, "%.2f", v);
            }
            @Override public Double fromString(String s) {
                try {
                    return Double.parseDouble(s.trim().replace(',', '.'));
                } catch (NumberFormatException ex) {
                    return factory.getValue();
                }
            }
        });
        factory.valueProperty().bindBidirectional(target);
        unbinders.add(() -> factory.valueProperty().unbindBidirectional(target));

        Spinner<Double> spinner = new Spinner<>(factory);
        spinner.setEditable(true);
        spinner.setMaxWidth(Double.MAX_VALUE);
        // Aplica el texto escrito al perder el foco
        spinner.focusedProperty().addListener((o, was, is) -> {
            if (!is) factory.setValue(factory.getConverter().fromString(spinner.getEditor().getText()));
        });
        return spinner;
    }

    private VBox field(String text, String icon, Region editor) {
        Label label = new Label(text, new FontIcon(icon));
        label.getStyleClass().add("inspector-label");
        return new VBox(6, label, editor);
    }

    public void setOnTest(Consumer<EffectBlock> onTest) { this.onTest = onTest; }
    public void setOnDelete(Consumer<EffectBlock> onDelete) { this.onDelete = onDelete; }
}
