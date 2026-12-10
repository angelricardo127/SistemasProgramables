/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/view/ActuatorView.java
 * Objetivo:  Vista en vivo de la CineSphere: anillo con ventiladores, plato de difusores y humidificadores según el ESP32 o la simulación
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.view;

import com.csc.model.ActuatorSimulator;
import com.csc.model.ActuatorSimulator.State;
import com.csc.model.EffectBlock;
import com.csc.model.EffectType;
import javafx.animation.AnimationTimer;
import javafx.geometry.VPos;
import javafx.scene.canvas.Canvas;
import javafx.scene.canvas.GraphicsContext;
import javafx.scene.control.Label;
import javafx.scene.layout.Pane;
import javafx.scene.layout.Priority;
import javafx.scene.layout.VBox;
import javafx.scene.paint.Color;
import javafx.scene.shape.ArcType;
import javafx.scene.shape.StrokeLineCap;
import javafx.scene.text.Font;
import javafx.scene.text.FontWeight;
import javafx.scene.text.TextAlignment;
import org.kordamp.ikonli.javafx.FontIcon;

import java.util.List;
import java.util.Locale;
import java.util.function.Supplier;

/**
 * Vista superior en vivo de la CineSphere (abajo a la derecha): anillo dentado que gira con el motor paso a paso,
 * los dos ventiladores montados en él, el plato de los difusores que gira con el servo y los 4 humidificadores.
 * <p>
 * Con el ESP32 conectado muestra dónde están de verdad los actuadores (lo que informa el ESP32, también al
 * conectarse: dónde se quedaron el motor y el servo). Sin conexión muestra lo que el ESP32 haría según la línea
 * de tiempo en la posición del cursor
 * ({@link ActuatorSimulator}); los bloques que se prueban con "Probar en el ESP32" se animan encima.
 */
public class ActuatorView extends VBox {

    private static final Color BG = Color.web("#1a1d25");
    private static final Color BASE = Color.web("#1f232d");
    private static final Color BASE_STROKE = Color.web("#363c4c");
    private static final Color RING = Color.web("#272c39");
    private static final Color MUTED = Color.web("#8b93a7");
    private static final Color TEXT = Color.web("#e6e8ee");
    private static final Color FAN = Color.web("#38bdf8");
    private static final Color SERVO = Color.web("#fb923c");
    private static final Color[] DIFFUSER = {
            Color.web("#a78bfa"), Color.web("#34d399"), Color.web("#facc15"), Color.web("#fb7185")};
    private static final String[] DIFFUSER_NAMES = {"Cítrico", "Mar", "Humo", "Humo"};
    /** Dientes de la corona (anillo giratorio) y del piñón del motor, según el modelo 3D. */
    public static final int RING_TEETH = 96;
    public static final int PINION_TEETH = 8;

    private final Canvas canvas = new Canvas();
    private final Label mode = new Label();
    private Supplier<State> source = State::idle;
    private Supplier<State> deviceSource = () -> null;
    private boolean real;

    // Prueba de un bloque suelto ("Probar en el ESP32"), animada encima de la línea de tiempo
    private EffectBlock testBlock;
    private long testStartNanos;
    private double testFromDeg;
    private double testFromServo;

    // Ángulo acumulado de las aspas (gira con la potencia)
    private double bladeAngle;
    private long lastFrame;
    private State shown = State.idle();

    public ActuatorView() {
        getStyleClass().add("actuator-view");
        setSpacing(6);

        Label title = new Label("Vista en vivo", new FontIcon("bi-broadcast-pin"));
        title.getStyleClass().add("panel-title");
        mode.getStyleClass().add("panel-subtitle");
        VBox header = new VBox(1, title, mode);


        Pane holder = new Pane(canvas);
        holder.setMinHeight(0);
        VBox.setVgrow(holder, Priority.ALWAYS);
        canvas.widthProperty().bind(holder.widthProperty());
        canvas.heightProperty().bind(holder.heightProperty());
        holder.setPrefHeight(360);

        getChildren().addAll(header, holder);

        new AnimationTimer() {
            @Override public void handle(long now) { frame(now); }
        }.start();
    }

    /** De dónde sale el estado de la línea de tiempo (se llama en cada cuadro). */
    public void setSource(Supplier<State> source) { this.source = source; }

    /** Estado real que informa el ESP32 (null si no hay conexión); si hay, manda sobre la simulación. */
    public void setDeviceSource(Supplier<State> deviceSource) { this.deviceSource = deviceSource; }

    /** Anima un bloque probado al instante, partiendo de lo que se ve ahora. */
    public void showTest(EffectBlock block) {
        if (block == null || block.getType().isAutomatic()) return;
        EffectBlock copy = new EffectBlock(block.getType(), 0, block.getDuration());
        if (block.getType().hasParam()) copy.setValue(block.getValue());
        copy.setTravel(block.getTravel());
        testBlock = copy;
        testStartNanos = System.nanoTime();
        testFromDeg = shown.stepperDeg();
        testFromServo = shown.servoAngle();
    }

    // ------------------------------------------------------------------ estado

    private State currentState(long now) {
        State device = deviceSource.get();
        real = device != null;
        if (real) {
            testBlock = null;
            mode.setText("Posición real que informa el ESP32");
            return device;
        }
        State base = source.get();
        if (testBlock == null) {
            mode.setText("Según la línea de tiempo, en el cursor");
            return base;
        }
        double elapsed = (now - testStartNanos) / 1e9;
        double length = testBlock.getDuration();
        if (testBlock.getType().movesStepper()) {
            length = Math.max(length, ActuatorSimulator.move(testBlock, testFromDeg).time());
        }
        if (elapsed > length + 0.3) {
            testBlock = null;
            mode.setText("Según la línea de tiempo, en el cursor");
            return base;
        }
        mode.setText("Probando un bloque");
        State t = ActuatorSimulator.at(List.of(testBlock), elapsed, testFromDeg, testFromServo);
        boolean[] d = base.diffusers().clone();
        for (int i = 0; i < 4; i++) d[i] |= t.diffusers()[i];
        return switch (testBlock.getType()) {
            case FAN_LEFT_TO_RIGHT, FAN_RIGHT_TO_LEFT -> new State(t.stepperDeg(), t.stepperTarget(),
                    t.stepperMoving(), t.fanPower(), base.servoAngle(), d);
            case SERVO_ROTATE -> new State(base.stepperDeg(), base.stepperTarget(), base.stepperMoving(),
                    base.fanPower(), t.servoAngle(), d);
            default -> new State(base.stepperDeg(), base.stepperTarget(), base.stepperMoving(),
                    base.fanPower(), base.servoAngle(), d);
        };
    }

    private void frame(long now) {
        if (getScene() == null || !isVisible()) return;
        double dt = lastFrame == 0 ? 0 : Math.min(0.1, (now - lastFrame) / 1e9);
        lastFrame = now;
        State s = currentState(now);
        // El servo real tarda un poco en llegar: se suaviza para que no salte
        double servo = shown.servoAngle() + (s.servoAngle() - shown.servoAngle()) * Math.min(1, dt * 8);
        // Lo real llega cada 0.5 s: el motor se anima hacia ese valor sin pasar su velocidad (1.5× la máxima)
        double deg = s.stepperDeg();
        if (real) {
            double maxStep = dt * EffectType.STEPPER_MAX_SPEED_DEG_S * 1.5;
            deg = shown.stepperDeg() + Math.max(-maxStep, Math.min(maxStep, deg - shown.stepperDeg()));
        }
        shown = new State(deg, s.stepperTarget(), s.stepperMoving(), s.fanPower(), servo, s.diffusers());
        bladeAngle = (bladeAngle + dt * 9 * s.fanPower()) % 360;
        draw(now / 1e9);
    }

    // ------------------------------------------------------------------ dibujo

    private void draw(double time) {
        double w = canvas.getWidth();
        double h = canvas.getHeight();
        GraphicsContext g = canvas.getGraphicsContext2D();
        g.setFill(BG);
        g.fillRect(0, 0, w, h);
        if (w < 40 || h < 80) return;

        double barsH = 112;
        double size = Math.min(w, h - barsH);
        if (size < 60) return;
        double r = size / 2 - 6;
        double cx = w / 2;
        double cy = 6 + r;
        State s = shown;

        drawBase(g, cx, cy, r);
        drawRing(g, cx, cy, r, s, time);
        drawPlate(g, cx, cy, r, s, time);
        drawReadouts(g, 8, cy + r + 12, w - 16, s);
    }

    /** Base fija: círculo exterior con marcas cada 30° y referencia de 0° arriba. */
    private void drawBase(GraphicsContext g, double cx, double cy, double r) {
        g.setFill(BASE);
        g.fillOval(cx - r, cy - r, 2 * r, 2 * r);
        g.setStroke(BASE_STROKE);
        g.setLineWidth(2);
        g.strokeOval(cx - r, cy - r, 2 * r, 2 * r);
        g.setLineWidth(1);
        for (int a = 0; a < 360; a += 30) {
            double rad = Math.toRadians(a);
            double in = a == 0 ? r - 10 : r - 6;
            g.setStroke(a == 0 ? MUTED : BASE_STROKE);
            g.strokeLine(cx + Math.sin(rad) * in, cy - Math.cos(rad) * in,
                    cx + Math.sin(rad) * (r - 1), cy - Math.cos(rad) * (r - 1));
        }
    }

    /**
     * Anillo dentado (corona de {@link #RING_TEETH} dientes) con los dos ventiladores. Lo mueve el piñón de
     * {@link #PINION_TEETH} dientes del motor paso a paso (modelo 3D: módulo 1.5), así que gira
     * motor / 12: los 1200° del motor (de punta a punta) son 100° del anillo. Al ser engrane externo, el piñón gira al revés que
     * el anillo; "izq → der" se dibuja como el anillo en sentido horario (los ventiladores pasan de izquierda a
     * derecha por el frente).
     */
    private void drawRing(GraphicsContext g, double cx, double cy, double r, State s, double time) {
        // A la mitad del recorrido (300°) los ventiladores quedan simétricos al frente
        double rot = Math.toRadians(ringDegrees(s.stepperDeg() - EffectType.STEPPER_LIMIT_DEG / 2));
        double outer = r * 0.62;
        double inner = r * 0.53;
        boolean fansOn = s.fanPower() > 0;

        // Dientes de la corona
        int teeth = RING_TEETH;
        double toothH = r * 0.035;
        drawGear(g, cx, cy, outer, toothH, teeth, rot, RING,
                s.stepperMoving() ? FAN.deriveColor(0, 1, 1, 0.8) : BASE_STROKE);
        // hueco del anillo
        g.setFill(BASE);
        g.fillOval(cx - inner, cy - inner, 2 * inner, 2 * inner);
        g.setStroke(BASE_STROKE);
        g.setLineWidth(1.2);
        g.strokeOval(cx - inner, cy - inner, 2 * inner, 2 * inner);

        // Marca de 0° del anillo (para ver cuánto ha girado)
        double mr = (outer + inner) / 2;
        g.setFill(fansOn || s.stepperMoving() ? FAN : MUTED);
        g.fillOval(cx + Math.sin(rot) * mr - 3, cy - Math.cos(rot) * mr - 3, 6, 6);

        // Piñón del motor: fijo en el frente (arriba), engranado por fuera de la corona; gira al revés
        double pr = r * 0.075;
        double pcy = cy - (outer + toothH / 2 + pr + toothH / 2);
        drawGear(g, cx, pcy, pr, toothH, PINION_TEETH, -Math.toRadians(s.stepperDeg()),
                Color.web("#30364a"), s.stepperMoving() ? FAN : MUTED);
        g.setFill(s.stepperMoving() ? FAN : MUTED);
        g.fillOval(cx - 2.5, pcy - 2.5, 5, 5);
        double pa = -Math.toRadians(s.stepperDeg());
        g.setStroke(s.stepperMoving() ? FAN : MUTED);
        g.setLineWidth(1.5);
        g.strokeLine(cx, pcy, cx + Math.sin(pa) * pr * 0.8, pcy - Math.cos(pa) * pr * 0.8);

        // Ventiladores sobre el anillo a ±60° del frente (como en el modelo 3D), apuntando al centro
        for (int side = -1; side <= 1; side += 2) {
            double a = rot + side * Math.toRadians(60);
            drawFan(g, cx, cy, r, a, s.fanPower(), time, side);
        }
    }

    /** Grados que gira el anillo de los ventiladores para un giro del motor (relación 96:8 = 12:1). */
    public static double ringDegrees(double motorDeg) {
        return motorDeg * PINION_TEETH / RING_TEETH;
    }

    private void drawGear(GraphicsContext g, double cx, double cy, double radius, double toothH, int teeth,
                          double rot, Color fill, Color stroke) {
        double[] xs = new double[teeth * 4];
        double[] ys = new double[teeth * 4];
        double step = 2 * Math.PI / teeth;
        for (int i = 0; i < teeth; i++) {
            double a0 = rot + step * i;
            double[] angs = {a0, a0 + step * 0.2, a0 + step * 0.5, a0 + step * 0.7};
            double[] rads = {radius, radius + toothH, radius + toothH, radius};
            for (int k = 0; k < 4; k++) {
                xs[i * 4 + k] = cx + Math.sin(angs[k]) * rads[k];
                ys[i * 4 + k] = cy - Math.cos(angs[k]) * rads[k];
            }
        }
        g.setFill(fill);
        g.fillPolygon(xs, ys, xs.length);
        g.setStroke(stroke);
        g.setLineWidth(1);
        g.strokePolygon(xs, ys, xs.length);
    }

    private void drawFan(GraphicsContext g, double cx, double cy, double r, double a,
                         double power, double time, int side) {
        boolean on = power > 0;
        double rad = r * 0.82;
        double fx = cx + Math.sin(a) * rad;
        double fy = cy - Math.cos(a) * rad;
        double len = r * 0.62;
        double thick = r * 0.18;

        // Brazo que une el ventilador con el anillo
        g.setStroke(BASE_STROKE);
        g.setLineWidth(3);
        g.strokeLine(cx + Math.sin(a) * r * 0.64, cy - Math.cos(a) * r * 0.64,
                cx + Math.sin(a) * (rad - thick / 2), cy - Math.cos(a) * (rad - thick / 2));

        g.save();
        g.translate(fx, fy);
        g.rotate(Math.toDegrees(a));
        // Viento hacia el centro (animado)
        if (on) {
            double alphaMax = 0.25 + 0.55 * power / 100.0;
            for (int i = 0; i < 3; i++) {
                double phase = (time * (0.8 + power / 80.0) + i / 3.0) % 1.0;
                double y = thick / 2 + 4 + phase * r * 0.2;
                g.setStroke(FAN.deriveColor(0, 1, 1, alphaMax * (1 - phase)));
                g.setLineWidth(2);
                g.setLineCap(StrokeLineCap.ROUND);
                for (double x = -len * 0.32; x <= len * 0.33; x += len * 0.32) {
                    g.strokeLine(x - 5, y, x + 5, y);
                }
            }
        }
        // Carcasa
        g.setFill(on ? FAN.deriveColor(0, 1, 0.35, 1) : RING);
        g.fillRoundRect(-len / 2, -thick / 2, len, thick, 8, 8);
        g.setStroke(on ? FAN : BASE_STROKE);
        g.setLineWidth(1.5);
        g.strokeRoundRect(-len / 2, -thick / 2, len, thick, 8, 8);
        // Dos rotores vistos de arriba: aspas que giran con la potencia
        for (int k = -1; k <= 1; k += 2) {
            double rx = k * len * 0.24;
            double rr = thick * 0.38;
            g.setStroke(on ? FAN : MUTED);
            g.setLineWidth(1.2);
            for (int b = 0; b < 3; b++) {
                double ang = Math.toRadians(bladeAngle * side + b * 120);
                g.strokeLine(rx, 0, rx + Math.cos(ang) * rr * 1.6, Math.sin(ang) * rr * 0.6);
            }
            g.setFill(on ? FAN : MUTED);
            g.fillOval(rx - 2, -2, 4, 4);
        }
        g.restore();
    }

    /** Plato de difusores: gira con el servo; los 4 humidificadores se iluminan y echan vapor. */
    private void drawPlate(GraphicsContext g, double cx, double cy, double r, State s, double time) {
        double pr = r * 0.44;
        // Recorrido del servo (0-180°) como arco guía alrededor del plato
        double track = r * 0.485;
        g.setStroke(SERVO.deriveColor(0, 1, 1, 0.25));
        g.setLineWidth(3);
        g.strokeArc(cx - track, cy - track, 2 * track, 2 * track, 0, 180, ArcType.OPEN);

        double rot = Math.toRadians(s.servoAngle() - 90);
        g.setFill(Color.web("#20242f"));
        g.fillOval(cx - pr, cy - pr, 2 * pr, 2 * pr);
        g.setStroke(SERVO.deriveColor(0, 1, 1, 0.6));
        g.setLineWidth(1.5);
        g.strokeOval(cx - pr, cy - pr, 2 * pr, 2 * pr);

        // Indicador del servo en el arco
        double ia = rot;
        double ix = cx + Math.sin(ia) * track;
        double iy = cy - Math.cos(ia) * track;
        g.setFill(SERVO);
        g.fillOval(ix - 5, iy - 5, 10, 10);
        g.setStroke(SERVO);
        g.setLineWidth(2);
        g.strokeLine(cx + Math.sin(ia) * pr * 0.55, cy - Math.cos(ia) * pr * 0.55,
                cx + Math.sin(ia) * pr, cy - Math.cos(ia) * pr);

        // Humidificadores 2x2 (giran con el plato)
        double off = pr * 0.4;
        double hr = pr * 0.27;
        double[][] pos = {{-off, -off}, {off, -off}, {-off, off}, {off, off}};
        for (int i = 0; i < 4; i++) {
            double px = pos[i][0] * Math.cos(rot) - pos[i][1] * Math.sin(rot);
            double py = pos[i][0] * Math.sin(rot) + pos[i][1] * Math.cos(rot);
            double hx = cx + px;
            double hy = cy + py;
            boolean on = s.diffusers()[i];
            Color c = DIFFUSER[i];
            if (on) {
                for (int k = 0; k < 3; k++) {
                    double phase = (time * 0.7 + k / 3.0) % 1.0;
                    double rr = hr * (1 + phase * 1.4);
                    g.setStroke(c.deriveColor(0, 1, 1, 0.55 * (1 - phase)));
                    g.setLineWidth(1.5);
                    g.strokeOval(hx - rr, hy - rr, 2 * rr, 2 * rr);
                }
            }
            g.setFill(on ? c.deriveColor(0, 1, 1, 0.85) : c.deriveColor(0, 0.5, 0.35, 1));
            g.fillOval(hx - hr, hy - hr, 2 * hr, 2 * hr);
            g.setStroke(c.deriveColor(0, 1, 1, on ? 1 : 0.5));
            g.setLineWidth(1.2);
            g.strokeOval(hx - hr, hy - hr, 2 * hr, 2 * hr);
            g.setFill(on ? Color.web("#14161c") : c.deriveColor(0, 0.6, 1.2, 0.9));
            g.setFont(Font.font("Segoe UI", FontWeight.BOLD, Math.max(8, hr * 0.8)));
            g.setTextAlign(TextAlignment.CENTER);
            g.setTextBaseline(VPos.CENTER);
            g.fillText(String.valueOf(i + 1), hx, hy);
        }
    }

    /** Barra de posición del motor (con su destino) y lecturas de ventiladores, servo y difusores. */
    private void drawReadouts(GraphicsContext g, double x, double y, double w, State s) {
        double lim = EffectType.STEPPER_LIMIT_DEG;
        g.setTextBaseline(VPos.TOP);
        g.setFont(Font.font("Segoe UI", FontWeight.BOLD, 11));
        g.setTextAlign(TextAlignment.LEFT);
        g.setFill(MUTED);
        g.fillText("Motor (izq → der)", x, y);
        g.setTextAlign(TextAlignment.RIGHT);
        g.setFill(TEXT);
        String pos = String.format(Locale.ROOT, "%d°", Math.round(s.stepperDeg()));
        if (s.stepperMoving()) pos += String.format(Locale.ROOT, " → %d°", Math.round(s.stepperTarget()));
        pos += String.format(Locale.ROOT, "  ·  anillo %.1f°", ringDegrees(s.stepperDeg()));
        g.fillText(pos, x + w, y);

        // Barra -lim … +lim
        double by = y + 28;
        g.setStroke(BASE_STROKE);
        g.setLineWidth(4);
        g.setLineCap(StrokeLineCap.ROUND);
        g.strokeLine(x + 4, by, x + w - 4, by);
        g.setLineWidth(1);
        g.setFont(Font.font("Segoe UI", 9));
        g.setTextAlign(TextAlignment.CENTER);
        for (double v : new double[]{0, lim / 4, lim / 2, lim * 3 / 4, lim}) {
            double tx = x + 4 + v / lim * (w - 8);
            g.setStroke(MUTED);
            g.strokeLine(tx, by - 5, tx, by + 5);
            g.setFill(MUTED);
            g.fillText(String.valueOf(Math.round(v)), tx, by + 7);
        }
        if (s.stepperMoving()) {
            double tx = x + 4 + Math.max(0, Math.min(lim, s.stepperTarget())) / lim * (w - 8);
            g.setStroke(FAN);
            g.setLineWidth(1.5);
            g.strokeOval(tx - 5, by - 5, 10, 10);
        }
        double mx = x + 4 + Math.max(0, Math.min(lim, s.stepperDeg())) / lim * (w - 8);
        g.setFill(FAN);
        g.fillPolygon(new double[]{mx - 6, mx + 6, mx}, new double[]{by - 12, by - 12, by - 3}, 3);

        // Ventiladores y servo
        double ry = by + 22;
        g.setFont(Font.font("Segoe UI", FontWeight.BOLD, 11));
        g.setTextAlign(TextAlignment.LEFT);
        g.setFill(s.fanPower() > 0 ? FAN : MUTED);
        g.fillText(String.format(Locale.ROOT, "Ventiladores %d %%", Math.round(s.fanPower())), x, ry);
        g.setTextAlign(TextAlignment.RIGHT);
        g.setFill(SERVO);
        g.fillText(String.format(Locale.ROOT, "Servo %d°", Math.round(s.servoAngle())), x + w, ry);

        // Chips de difusores
        double cyy = ry + 20;
        double cw = (w - 3 * 6) / 4;
        g.setFont(Font.font("Segoe UI", FontWeight.BOLD, 10));
        g.setTextAlign(TextAlignment.CENTER);
        g.setTextBaseline(VPos.CENTER);
        for (int i = 0; i < 4; i++) {
            double chx = x + i * (cw + 6);
            boolean on = s.diffusers()[i];
            Color c = DIFFUSER[i];
            g.setFill(on ? c.deriveColor(0, 1, 1, 0.9) : RING);
            g.fillRoundRect(chx, cyy, cw, 18, 9, 9);
            g.setStroke(c.deriveColor(0, 1, 1, on ? 1 : 0.45));
            g.setLineWidth(1);
            g.strokeRoundRect(chx, cyy, cw, 18, 9, 9);
            g.setFill(on ? Color.web("#14161c") : c.deriveColor(0, 0.7, 1, 0.8));
            g.fillText("D" + (i + 1) + " " + DIFFUSER_NAMES[i], chx + cw / 2, cyy + 9);
        }
    }
}
