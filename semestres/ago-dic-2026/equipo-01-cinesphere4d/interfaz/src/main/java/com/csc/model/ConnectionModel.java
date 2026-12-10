/* ============================================
 * Proyecto:  cineSphere4D
 * Archivo:   interfaz/src/main/java/com/csc/model/ConnectionModel.java
 * Objetivo:  Guardar el estado de la conexión con el ESP32 (medio, PIN, estado) y de la ESP32-CAM (UART, WiFi, IP)
 * Equipo:    Equipo 01
 *            - Aguirre García Gabriel Enrique — 23240414
 *            - Becerra Godinez Cristofer Haret — 23240370
 *            - Ramos López Héctor Daniel — 23240423
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
package com.csc.model;

import javafx.beans.property.BooleanProperty;
import javafx.beans.property.ObjectProperty;
import javafx.beans.property.SimpleBooleanProperty;
import javafx.beans.property.SimpleObjectProperty;
import javafx.beans.property.SimpleStringProperty;
import javafx.beans.property.StringProperty;

/**
 * Estado de la conexión con el ESP32 (medio, dirección, PIN, estado y último mensaje)
 * y de la ESP32-CAM que cuelga de él por UART (enlace, WiFi, red e IP).
 */
public class ConnectionModel {

    /** PIN por defecto (BLE_PIN en firmware/config.py). */
    public static final String DEFAULT_PIN = "4321";

    private final ObjectProperty<Transport> transport = new SimpleObjectProperty<>(Transport.BLUETOOTH);
    /** Nombre Bluetooth del ESP32 o su IP en WiFi, según {@link #transport}. */
    private final StringProperty host = new SimpleStringProperty(Transport.BLUETOOTH.getDefaultAddress());
    private final StringProperty pin = new SimpleStringProperty(DEFAULT_PIN);
    private final ObjectProperty<ConnectionState> state = new SimpleObjectProperty<>(ConnectionState.DISCONNECTED);
    private final StringProperty message = new SimpleStringProperty(
            "Enciende el ESP32 y pulsa Conectar (Bluetooth)");
    private final BooleanProperty syncWithVideo = new SimpleBooleanProperty(true);

    // ---- ESP32-CAM (la informa el ESP32 en cada "status")
    /** true si el ESP32 recibe mensajes de la cámara por UART. */
    private final BooleanProperty camLink = new SimpleBooleanProperty(false);
    /** "no_config", "connecting", "connected", "error" o "unknown". */
    private final StringProperty camWifi = new SimpleStringProperty("unknown");
    private final StringProperty camSsid = new SimpleStringProperty("");
    private final StringProperty camIp = new SimpleStringProperty("");
    private final StringProperty camError = new SimpleStringProperty("");

    public ConnectionModel() {
        // Al cambiar de medio, si la dirección era la de por defecto se cambia por la del otro medio
        transport.addListener((o, old, now) -> {
            if (old != null && now != null && (getHost() == null || getHost().isBlank()
                    || getHost().equals(old.getDefaultAddress()))) {
                setHost(now.getDefaultAddress());
            }
        });
    }

    public Transport getTransport() { return transport.get(); }
    public void setTransport(Transport value) { transport.set(value); }
    public ObjectProperty<Transport> transportProperty() { return transport; }

    public String getHost() { return host.get(); }
    public void setHost(String value) { host.set(value); }
    public StringProperty hostProperty() { return host; }

    public String getPin() { return pin.get(); }
    public void setPin(String value) { pin.set(value); }
    public StringProperty pinProperty() { return pin; }

    public ConnectionState getState() { return state.get(); }
    public void setState(ConnectionState value) { state.set(value); }
    public ObjectProperty<ConnectionState> stateProperty() { return state; }

    public String getMessage() { return message.get(); }
    public void setMessage(String value) { message.set(value); }
    public StringProperty messageProperty() { return message; }

    public boolean isConnected() { return getState() == ConnectionState.CONNECTED; }

    public boolean isSyncWithVideo() { return syncWithVideo.get(); }
    public BooleanProperty syncWithVideoProperty() { return syncWithVideo; }

    public boolean isCamLink() { return camLink.get(); }
    public void setCamLink(boolean value) { camLink.set(value); }
    public BooleanProperty camLinkProperty() { return camLink; }

    public String getCamWifi() { return camWifi.get(); }
    public void setCamWifi(String value) { camWifi.set(value); }
    public StringProperty camWifiProperty() { return camWifi; }

    public String getCamSsid() { return camSsid.get(); }
    public void setCamSsid(String value) { camSsid.set(value); }
    public StringProperty camSsidProperty() { return camSsid; }

    public String getCamIp() { return camIp.get(); }
    public void setCamIp(String value) { camIp.set(value); }
    public StringProperty camIpProperty() { return camIp; }

    public String getCamError() { return camError.get(); }
    public void setCamError(String value) { camError.set(value); }
    public StringProperty camErrorProperty() { return camError; }

    /** Olvida el estado de la cámara (al desconectarse del ESP32). */
    public void clearCamera() {
        setCamLink(false);
        setCamWifi("unknown");
        setCamSsid("");
        setCamIp("");
        setCamError("");
    }

    // ---- Actuadores reales (los informa el ESP32 en cada "status"; null si no hay conexión)
    private final ObjectProperty<ActuatorSimulator.State> deviceState = new SimpleObjectProperty<>();

    /** Dónde están de verdad el motor, el servo, los ventiladores y los difusores (null sin conexión). */
    public ActuatorSimulator.State getDeviceState() { return deviceState.get(); }
    public void setDeviceState(ActuatorSimulator.State s) { deviceState.set(s); }
    public ObjectProperty<ActuatorSimulator.State> deviceStateProperty() { return deviceState; }
}
