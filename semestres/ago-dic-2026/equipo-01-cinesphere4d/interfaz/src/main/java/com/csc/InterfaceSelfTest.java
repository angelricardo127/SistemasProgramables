/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/InterfaceSelfTest.java
 * Objetivo:  Prueba automática de la interfaz real contra el ESP32: conectar por Bluetooth, probar cada actuador y ejecutar una secuencia
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc;

import com.csc.controller.ConnectionController;
import com.csc.controller.MainController;
import com.csc.model.EffectBlock;
import com.csc.model.EffectType;
import com.csc.model.TimelineModel;
import com.csc.model.Transport;
import javafx.application.Application;
import javafx.application.Platform;
import javafx.embed.swing.SwingFXUtils;
import javafx.fxml.FXMLLoader;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.control.Button;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Label;
import javafx.scene.control.TextField;
import javafx.stage.Stage;

import javax.imageio.ImageIO;
import java.io.File;
import java.lang.reflect.Field;
import java.util.Objects;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;

/**
 * Prueba automática de la interfaz real contra el ESP32: abre la ventana, se conecta por Bluetooth
 * con los controles de la barra, prueba cada actuador con la misma acción que el botón "Probar"
 * y ejecuta una secuencia con "Enviar", "Ejecutar" y "Detener".
 *
 * Uso: java -m com.csc/com.csc.InterfaceSelfTest [carpeta-de-capturas]
 */
public class InterfaceSelfTest extends Application {

    private Scene scene;
    private MainController controller;
    private File shots;
    private int failures;

    @Override
    public void start(Stage stage) throws Exception {
        FXMLLoader loader = new FXMLLoader(CineSphereApplication.class.getResource("view/main-view.fxml"));
        Parent root = loader.load();
        controller = loader.getController();
        scene = new Scene(root, 1360, 840);
        scene.getStylesheets().add(Objects.requireNonNull(
                CineSphereApplication.class.getResource("styles/cinesphere.css")).toExternalForm());
        stage.setTitle("CineSphere - prueba automática");
        stage.setScene(scene);
        stage.show();
        shots = new File(getParameters().getRaw().isEmpty() ? "target/selftest" : getParameters().getRaw().get(0));
        shots.mkdirs();

        Thread t = new Thread(() -> {
            try {
                run();
            } catch (Throwable e) {
                failures++;
                System.out.println("FALLO: " + e);
            }
            System.out.println(failures == 0 ? "RESULTADO: OK" : "RESULTADO: " + failures + " fallo(s)");
            try {
                fx(() -> { controller.shutdown(); return null; });
                Thread.sleep(500);
            } catch (Exception ignored) {
                // se sale de todos modos
            }
            Platform.exit();
            System.exit(failures == 0 ? 0 : 1);
        }, "selftest");
        t.setDaemon(true);
        t.start();
    }

    private void run() throws Exception {
        // ---- Conectar con la ventana "Conexión", como lo haría el usuario
        fx(() -> {
            ((Button) scene.lookup("#connectionButton")).fire();
            Scene dialog = controller.openConnectionDialog().getScene();
            @SuppressWarnings("unchecked")
            ComboBox<Transport> box = (ComboBox<Transport>) dialog.lookup("#transportBox");
            box.setValue(Transport.BLUETOOTH);
            ((TextField) dialog.lookup("#hostField")).setText("CineSphere");
            ((TextField) dialog.lookup("#pinField")).setText("4321");
            ((Button) dialog.lookup("#connectButton")).fire();
            return null;
        });
        long end = System.currentTimeMillis() + 25000;
        while (System.currentTimeMillis() < end && !"Conectado".equals(text("#connectionStateLabel"))) Thread.sleep(250);
        report("Conexión", "Conectado".equals(text("#connectionStateLabel")), status());
        snapshot("1_conectado");
        snapshotDialog("1b_ventana_conexion");
        if (!"Conectado".equals(text("#connectionStateLabel"))) return;
        String cam = fx(() -> ((Label) controller.openConnectionDialog().getScene().lookup("#camStateLabel")).getText());
        System.out.println("INFO  Cámara: " + cam);

        TimelineModel timeline = field("timelineModel", TimelineModel.class);
        ConnectionController connection = field("connection", ConnectionController.class);

        // ---- Botón "Probar" de cada tipo de bloque
        Object[][] cases = {
                {EffectType.SERVO_ROTATE, 30.0, 2.0},
                {EffectType.SERVO_ROTATE, 150.0, 2.0},
                {EffectType.DIFFUSER_1, 0.0, 2.0},
                {EffectType.DIFFUSER_2, 0.0, 2.0},
                {EffectType.DIFFUSER_3, 0.0, 2.0},
                {EffectType.DIFFUSER_4, 0.0, 2.0},
                {EffectType.FAN_LEFT_TO_RIGHT, 60.0, 3.0},
                {EffectType.FAN_RIGHT_TO_LEFT, 100.0, 3.0},
        };
        for (Object[] c : cases) {
            EffectType type = (EffectType) c[0];
            EffectBlock block = new EffectBlock(type, 0, (Double) c[2]);
            if (type.hasParam()) block.setValue((Double) c[1]);
            fx(() -> { connection.test(block); return null; });
            Thread.sleep(700);
            String msg = status();
            report("Probar " + type.getLabel() + (type.hasParam() ? " (" + block.formatValue() + ")" : ""),
                    msg.startsWith("Probando"), msg);
            Thread.sleep((long) ((Double) c[2] * 1000));
        }

        // ---- Secuencia completa: Enviar, Ejecutar desde 0 y Detener
        fx(() -> {
            timeline.addBlock(EffectType.DIFFUSER_1, 0, 2);
            timeline.addBlock(EffectType.DIFFUSER_3, 1, 2);
            EffectBlock servo = timeline.addBlock(EffectType.SERVO_ROTATE, 0.5, 2);
            servo.setValue(45);
            EffectBlock fan = timeline.addBlock(EffectType.FAN_LEFT_TO_RIGHT, 1, 3);
            fan.setValue(80);
            timeline.setPlayheadTime(0);
            ((Button) scene.lookup("#uploadButton")).fire();
            return null;
        });
        Thread.sleep(1500);
        report("Enviar secuencia", status().startsWith("Secuencia enviada"), status());
        fx(() -> { ((Button) scene.lookup("#runButton")).fire(); return null; });
        Thread.sleep(1500);
        report("Ejecutar secuencia", status().startsWith("Ejecutando"), status());
        snapshot("2_ejecutando");
        Thread.sleep(3000);
        fx(() -> { ((Button) scene.lookup("#stopButton")).fire(); return null; });
        Thread.sleep(1200);
        report("Detener", status().startsWith("ESP32 detenido"), status());
        report("Sigue conectado", "Conectado".equals(text("#connectionStateLabel")), text("#connectionStateLabel"));
        snapshot("3_final");
    }

    // ------------------------------------------------------------------ utilidades

    private void report(String step, boolean ok, String detail) {
        if (!ok) failures++;
        System.out.println((ok ? "OK    " : "FALLO ") + step + "  |  " + detail);
    }

    private String status() throws Exception { return text("#connectionMessageLabel"); }

    private String text(String id) throws Exception {
        return fx(() -> ((Label) scene.lookup(id)).getText());
    }

    private <T> T field(String name, Class<T> type) throws Exception {
        Field f = MainController.class.getDeclaredField(name);
        f.setAccessible(true);
        return type.cast(f.get(controller));
    }

    private void snapshot(String name) throws Exception {
        File file = new File(shots, name + ".png");
        fx(() -> {
            ImageIO.write(SwingFXUtils.fromFXImage(scene.snapshot(null), null), "png", file);
            return null;
        });
        System.out.println("Captura: " + file.getAbsolutePath());
    }

    private void snapshotDialog(String name) throws Exception {
        File file = new File(shots, name + ".png");
        fx(() -> {
            Scene dialog = controller.openConnectionDialog().getScene();
            ImageIO.write(SwingFXUtils.fromFXImage(dialog.snapshot(null), null), "png", file);
            return null;
        });
        System.out.println("Captura: " + file.getAbsolutePath());
    }

    private static <T> T fx(Callable<T> task) throws Exception {
        FutureTask<T> f = new FutureTask<>(task);
        Platform.runLater(f);
        return f.get();
    }

    public static void main(String[] args) {
        launch(args);
    }
}
