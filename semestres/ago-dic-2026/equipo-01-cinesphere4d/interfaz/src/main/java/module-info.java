/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/module-info.java
 * Objetivo:  Declarar el módulo com.csc de la interfaz: módulos que usa (JavaFX, HTTP, SimpleJavaBLE) y paquetes que abre a JavaFX
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
module com.csc {
    requires javafx.controls;
    requires javafx.fxml;
    requires javafx.web;
    requires javafx.media;
    requires java.net.http;
    requires org.simpleble;     // Bluetooth Low Energy (SimpleJavaBLE)
    requires javafx.swing;      // capturas de pantalla de InterfaceSelfTest
    requires java.desktop;

    requires org.controlsfx.controls;
    requires com.dlsc.formsfx;
    requires net.synedra.validatorfx;
    requires org.kordamp.ikonli.javafx;
    requires org.kordamp.ikonli.bootstrapicons;
    requires org.kordamp.bootstrapfx.core;
    requires eu.hansolo.tilesfx;

    // MVC
    opens com.csc to javafx.fxml;
    opens com.csc.controller to javafx.fxml;
    opens com.csc.view to javafx.fxml;

    exports com.csc;
    exports com.csc.model;
    exports com.csc.view;
    exports com.csc.controller;
    exports com.csc.service;
}
