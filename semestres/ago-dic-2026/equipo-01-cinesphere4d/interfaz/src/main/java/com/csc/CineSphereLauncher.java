/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/CineSphereLauncher.java
 * Objetivo:  Punto de entrada para ejecutar la interfaz desde el IDE sin configurar el module-path de JavaFX
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc;

import javafx.application.Application;

/**
 * Punto de entrada para ejecutar desde el IDE (evita el error
 * "JavaFX runtime components are missing" al lanzar sin module-path).
 */
public class CineSphereLauncher {
    public static void main(String[] args) {
        Application.launch(CineSphereApplication.class, args);
    }
}
