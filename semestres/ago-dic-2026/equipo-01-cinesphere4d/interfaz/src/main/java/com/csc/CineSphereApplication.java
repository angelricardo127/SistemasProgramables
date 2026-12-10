/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/CineSphereApplication.java
 * Objetivo:  Aplicación JavaFX: carga main-view.fxml, aplica el tema y abre la ventana principal de CineSphere
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc;

import com.csc.controller.MainController;
import javafx.application.Application;
import javafx.fxml.FXMLLoader;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.stage.Stage;

import java.io.IOException;
import java.util.Objects;

public class CineSphereApplication extends Application {

    @Override
    public void start(Stage stage) throws IOException {
        FXMLLoader loader = new FXMLLoader(CineSphereApplication.class.getResource("view/main-view.fxml"));
        Parent root = loader.load();
        MainController controller = loader.getController();
        stage.setOnHidden(e -> controller.shutdown());   // suelta el Bluetooth al cerrar

        Scene scene = new Scene(root, 1360, 840);
        scene.getStylesheets().add(Objects.requireNonNull(
                CineSphereApplication.class.getResource("styles/cinesphere.css")).toExternalForm());

        stage.setTitle("CineSphere - Configurador de efectos");
        stage.setMinWidth(980);
        stage.setMinHeight(640);
        stage.setScene(scene);
        stage.show();
    }

    public static void main(String[] args) {
        launch(args);
    }
}
