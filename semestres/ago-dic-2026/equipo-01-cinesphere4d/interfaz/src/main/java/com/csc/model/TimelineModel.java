/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/TimelineModel.java
 * Objetivo:  Estado de la línea de tiempo: bloques, duración total, cursor de reproducción y bloque seleccionado
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import javafx.beans.property.DoubleProperty;
import javafx.beans.property.ObjectProperty;
import javafx.beans.property.SimpleDoubleProperty;
import javafx.beans.property.SimpleObjectProperty;
import javafx.collections.FXCollections;
import javafx.collections.ObservableList;

import java.util.ArrayList;
import java.util.List;

/**
 * Estado de la línea de tiempo: bloques, duración total, cursor de
 * reproducción y bloque seleccionado. La vista observa este modelo.
 */
public class TimelineModel {

    public static final double DEFAULT_DURATION = 60;
    public static final double DEFAULT_BLOCK_DURATION = 2.0;

    private final ObservableList<EffectBlock> blocks = FXCollections.observableArrayList();
    private final DoubleProperty totalDuration = new SimpleDoubleProperty(DEFAULT_DURATION);
    private final DoubleProperty playheadTime = new SimpleDoubleProperty(0);
    private final ObjectProperty<EffectBlock> selected = new SimpleObjectProperty<>();

    /**
     * Crea un bloque y lo selecciona. Respeta la duración mínima del tipo y,
     * si el hueco pedido está ocupado, lo coloca en el hueco libre más cercano
     * de su carril (pegado al bloque vecino). Devuelve {@code null} si no cabe.
     */
    public EffectBlock addBlock(EffectType type, double start, double duration) {
        double total = getTotalDuration();
        double min = type.getMinDuration();
        double d = Math.min(Math.max(duration, min), total);
        double s = findFreeStart(type.getLane(), start, d, null);
        if (Double.isNaN(s) && d > min) {          // no cabe completo: probar con la duración mínima
            d = min;
            s = findFreeStart(type.getLane(), start, d, null);
        }
        if (Double.isNaN(s) || d < min - EPS) return null;
        EffectBlock block = new EffectBlock(type, s, d);
        blocks.add(block);
        selected.set(block);
        return block;
    }

    // ------------------------------------------------------------------ colocación sin solapes

    private static final double EPS = 1e-6;

    /**
     * Inicio libre más cercano a {@code desired} para un bloque de duración {@code d}
     * en el carril {@code lane}, sin salirse de [0, total] ni solaparse con otros bloques
     * del carril (se ignora {@code exclude}). Devuelve {@code NaN} si no hay hueco.
     */
    public double findFreeStart(int lane, double desired, double d, EffectBlock exclude) {
        double total = getTotalDuration();
        if (d > total + EPS) return Double.NaN;
        List<EffectBlock> others = laneBlocks(lane, exclude);

        List<Double> candidates = new ArrayList<>();
        candidates.add(clamp(desired, 0, total - d));
        for (EffectBlock o : others) {
            candidates.add(o.getEnd());          // justo después del vecino
            candidates.add(o.getStart() - d);    // justo antes del vecino
        }

        double best = Double.NaN;
        for (double c : candidates) {
            if (c < -EPS || c + d > total + EPS || overlaps(c, d, others)) continue;
            if (Double.isNaN(best) || Math.abs(c - desired) < Math.abs(best - desired)) best = c;
        }
        return Double.isNaN(best) ? best : clamp(best, 0, total - d);
    }

    /** Mueve el bloque al hueco libre más cercano a {@code desiredStart} (o lo deja donde está). */
    public void moveBlock(EffectBlock block, double desiredStart) {
        double s = findFreeStart(block.getType().getLane(), desiredStart, block.getDuration(), block);
        if (!Double.isNaN(s)) block.setStart(s);
    }

    /** Cambia el final del bloque sin pasar del siguiente bloque del carril ni bajar de la duración mínima. */
    public void resizeEnd(EffectBlock block, double desiredEnd) {
        double start = block.getStart();
        double limit = getTotalDuration();
        for (EffectBlock o : laneBlocks(block.getType().getLane(), block)) {
            if (o.getStart() >= start - EPS) limit = Math.min(limit, o.getStart());
        }
        double end = clamp(desiredEnd, start + block.getMinDuration(), Math.max(start + block.getMinDuration(), limit));
        block.setDuration(end - start);
    }

    /** Cambia el inicio del bloque (manteniendo su final) sin pasar del bloque anterior del carril. */
    public void resizeStart(EffectBlock block, double desiredStart) {
        double end = block.getEnd();
        double limit = 0;
        for (EffectBlock o : laneBlocks(block.getType().getLane(), block)) {
            if (o.getEnd() <= end + EPS && o.getStart() < block.getStart()) limit = Math.max(limit, o.getEnd());
        }
        double s = clamp(desiredStart, limit, Math.max(limit, end - block.getMinDuration()));
        block.setStart(s);
        block.setDuration(end - s);
    }

    /** Fija la duración respetando el mínimo del tipo y el bloque siguiente. */
    public void setBlockDuration(EffectBlock block, double duration) {
        resizeEnd(block, block.getStart() + duration);
    }

    private List<EffectBlock> laneBlocks(int lane, EffectBlock exclude) {
        List<EffectBlock> list = new ArrayList<>();
        for (EffectBlock b : blocks) {
            if (b != exclude && b.getType().getLane() == lane) list.add(b);
        }
        return list;
    }

    private static boolean overlaps(double start, double d, List<EffectBlock> others) {
        for (EffectBlock o : others) {
            if (o.getStart() < start + d - EPS && start < o.getEnd() - EPS) return true;
        }
        return false;
    }

    public void removeBlock(EffectBlock block) {
        if (block == null) return;
        blocks.remove(block);
        if (selected.get() == block) selected.set(null);
    }

    /** Reemplaza todos los bloques (al cargar un preset). {@code duration} <= 0 deja la duración actual. Se recortan a la duración y se saltan los que se enciman. */
    public void replaceBlocks(List<EffectBlock> list, double duration) {
        selected.set(null);
        blocks.clear();
        if (duration > 0) setTotalDuration(duration);           // <= 0: se queda la duración actual (la del video)
        double total = getTotalDuration();
        for (EffectBlock b : list) {
            if (b.getStart() >= total - EPS) continue;
            if (b.getEnd() > total) b.setDuration(Math.max(b.getMinDuration(), total - b.getStart()));
            if (overlaps(b.getStart(), b.getDuration(), laneBlocks(b.getType().getLane(), null))) continue;
            blocks.add(b);
        }
    }

    public void removeSelected() {
        removeBlock(selected.get());
    }

    private static double clamp(double v, double min, double max) {
        return Math.max(min, Math.min(max, v));
    }

    public ObservableList<EffectBlock> getBlocks() { return blocks; }

    public double getTotalDuration() { return totalDuration.get(); }
    public void setTotalDuration(double seconds) { totalDuration.set(Math.max(1, seconds)); }
    public DoubleProperty totalDurationProperty() { return totalDuration; }

    public double getPlayheadTime() { return playheadTime.get(); }
    public void setPlayheadTime(double seconds) { playheadTime.set(seconds); }
    public DoubleProperty playheadTimeProperty() { return playheadTime; }

    public EffectBlock getSelected() { return selected.get(); }
    public void select(EffectBlock block) { selected.set(block); }
    public ObjectProperty<EffectBlock> selectedProperty() { return selected; }
}
