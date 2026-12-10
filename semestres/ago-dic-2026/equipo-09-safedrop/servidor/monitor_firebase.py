# ============================================
# Proyecto: SafeDrop IA
# Archivo: monitor_firebase.py
# Objetivo: Registrar sensores, estados, decisiones IA y entregas en Firestore.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# Proyecto: SafeDrop | Equipo 09 | Sistemas Programables
# Integrantes: Alan Medina Rivas; Victor Hugo Ojeda Cabrera.
# Objetivo: registrar sensores, IA, QR, estados y entregas en Firestore.
# Monitor pasivo: nunca publica comandos MQTT ni controla actuadores.
import json
import math
import os
import re
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from historial import visita_activa

PROYECTO = 'safedrop-19a51'
INTERVALO_S = 60
VIGENCIA_S = 30
MAX_COLA = 1000
TOPICOS = {
    'safedrop/sensores/pir': 'pir',
    'safedrop/sensores/ldr': 'ldr',
    'safedrop/sensores/distancia': 'distancia_cm',
    'safedrop/sensores/peso_g': 'peso_g',
}
RELE = 'safedrop/estado/rele'
SEGURO = 'safedrop/estado/puerta'
CAMARA = 'safedrop/camara/estado'
QR = 'safedrop/eventos/qr'
IA = 'safedrop/ia/resultado'
PAQUETE = 'safedrop/eventos/paquete'
PAQUETE_DATOS = 'safedrop/eventos/paquete_datos'
VIGENCIA_DETALLE_S = 5
SUSCRIPCIONES = [*TOPICOS, RELE, SEGURO, CAMARA, QR, IA, PAQUETE, PAQUETE_DATOS]


def convertir(campo, texto):
    valor = float(texto)
    if not math.isfinite(valor):
        raise ValueError('Lectura no finita')
    if campo == 'pir':
        if valor not in (0, 1):
            raise ValueError('PIR invalido')
        return int(valor)
    if campo == 'ldr':
        if not 0 <= valor <= 4095 or not valor.is_integer():
            raise ValueError('LDR invalido')
        return int(valor)
    if campo == 'distancia_cm' and valor <= 0:
        raise ValueError('Distancia invalida')
    return valor


def captura(lecturas, ahora):
    datos = {campo: None for campo in TOPICOS.values()}
    edades = dict(datos)
    for campo, (valor, marca) in lecturas.items():
        edad = max(0, ahora - marca)
        edades[campo] = round(edad, 1)
        if edad <= VIGENCIA_S:
            datos[campo] = valor
    if all(v is None for v in datos.values()):
        return None
    return {**datos, 'edad_lecturas_s': edades,
            'lecturas_completas': all(v is not None for v in datos.values())}


def validar_ia(texto):
    d = json.loads(texto)
    if not isinstance(d, dict):
        raise ValueError('IA invalida')
    estado = d.get('estado')
    if estado == 'ERROR_IA':
        motivo = d.get('motivo', 'desconocido')
        if motivo not in ('timeout_captura', 'mqtt', 'captura_o_analisis'):
            motivo = 'desconocido'
        return {'estado': estado, 'motivo': motivo}
    if estado not in ('PERSONA_DETECTADA', 'SIN_PERSONA'):
        raise ValueError('Estado IA invalido')
    n, conf, t = d.get('personas'), d.get('confianzas_pct'), d.get('tiempo_ia_s')
    if (type(n) is not int or not 0 <= n <= 1000 or not isinstance(conf, list)
            or len(conf) != n or (estado == 'PERSONA_DETECTADA') != (n > 0)
            or any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 100 for x in conf)
            or type(t) not in (int, float) or not math.isfinite(t) or t < 0):
        raise ValueError('Resultado IA invalido')
    return {'estado': estado, 'personas': n, 'confianzas_pct': conf, 'tiempo_ia_s': t}


def validar_detalle_paquete(texto):
    d = json.loads(texto)
    if not isinstance(d, dict):
        raise ValueError('Detalle de paquete invalido')
    base, total = d.get('peso_base_g'), d.get('peso_total_g')
    if any(type(v) not in (int, float) or not math.isfinite(v)
           or not -15 <= v <= 5000 for v in (base, total)):
        raise ValueError('Pesos fuera de rango')
    if total - base < 19.98:  # tolerancia de redondeo del JSON a dos decimales
        raise ValueError('Incremento de peso invalido')
    resultado = {'peso_base_g': base, 'peso_total_g': total,
                 'peso_paquete_estimado_g': round(total - base, 2)}
    vid = d.get('visita_id')
    if isinstance(vid,str) and re.fullmatch(r'[0-9]{8}T[0-9]{6}_[0-9a-f]{6}_[0-9a-f]{10}',vid):
        resultado['visita_id'] = vid
    return resultado


class Monitor:
    def __init__(self, contexto_sesion=None):
        self.contexto_sesion = contexto_sesion
        self.mutex = threading.Lock()
        self.lecturas = {}
        self.estados = {'rele': None, 'seguro_ordenado': None, 'camara': None,
                        'mqtt_conectado': False}
        self.revision = 0
        self.cola = deque()
        self.perdidos = 0
        self.entrega = None
        self.base = None
        self.detalle_deposito = None

    def agregar(self, coleccion, identificador, datos):
        # Se invoca bajo el mutex. ID fijo para reintentos idempotentes.
        if len(self.cola) >= MAX_COLA:
            self.perdidos += 1
            print('AVISO: cola llena; evento no registrado. Total:', self.perdidos, flush=True)
            return
        self.cola.append((coleccion, identificador, datos))

    def conexion(self, conectado):
        with self.mutex:
            self.lecturas.clear()
            self.estados = {'rele': None, 'seguro_ordenado': None, 'camara': None,
                            'mqtt_conectado': conectado}
            # No vincular un cierre tras perder la continuidad MQTT.
            self.entrega = None
            self.base = None
            self.detalle_deposito = None
            self.revision += 1

    def peso_reciente(self, ahora):
        par = self.lecturas.get('peso_g')
        return par[0] if par and 0 <= ahora - par[1] <= VIGENCIA_S else None

    def mensaje(self, topico, texto, retenido=False, ahora=None, fecha=None):
        ahora = time.monotonic() if ahora is None else ahora
        fecha = datetime.now(timezone.utc) if fecha is None else fecha
        # Solo aceptar el estado retenido de la camara, nunca eventos retenidos.
        if retenido and topico != CAMARA:
            return
        if topico in TOPICOS:
            campo = TOPICOS[topico]
            valor = convertir(campo, texto)
            with self.mutex:
                self.lecturas[campo] = (valor, ahora)
            return
        if topico == PAQUETE_DATOS:
            detalle = validar_detalle_paquete(texto)
            with self.mutex:
                self.detalle_deposito = (detalle, ahora)
            return
        if topico == IA:
            datos_ia = validar_ia(texto)
        with self.mutex:
            if topico in (RELE, SEGURO, CAMARA):
                campo, opciones = {
                    RELE: ('rele', ('0', '1')),
                    SEGURO: ('seguro_ordenado', ('ABIERTA', 'CERRADA', 'SIN_CALIBRAR')),
                    CAMARA: ('camara', ('CONECTADA', 'DESCONECTADA')),
                }[topico]
                if texto not in opciones:
                    raise ValueError('Estado invalido')
                valor = int(texto) if topico == RELE else texto
                anterior = self.estados[campo]
                if anterior == valor:
                    return
                self.estados[campo] = valor
                self.revision += 1
                if topico == SEGURO:
                    self.detalle_deposito = None
                    if valor == 'ABIERTA':
                        self.entrega = None
                        # Solo estimar incremento si vimos una transicion desde cerrado.
                        self.base = self.peso_reciente(ahora) if anterior == 'CERRADA' else None
                    elif valor == 'CERRADA':
                        if self.entrega:
                            self.agregar('entregas', self.entrega, {
                                'estado': 'BLOQUEO_ORDENADO', 'fecha_bloqueo_pc': fecha,
                                'seguro_ordenado': 'CERRADA', 'cierre_fisico_verificado': False})
                        self.entrega = None
                        self.base = None
                    else:
                        self.entrega = None
                        self.base = None
            elif topico == QR:
                if texto not in ('AUTORIZADO', 'RECHAZADO', 'SIN_QR'):
                    raise ValueError('Evento QR invalido')
                self.agregar('autorizaciones', uuid.uuid4().hex,
                             {'estado': texto, 'fecha_pc': fecha})
            elif topico == IA:
                self.agregar('eventos_ia', uuid.uuid4().hex,
                             {**datos_ia, 'fecha_pc': fecha})
            elif topico == PAQUETE and texto == 'BLOQUEO_CANCELADO_PESO':
                if self.entrega and self.estados['seguro_ordenado'] == 'ABIERTA':
                    self.agregar('entregas', self.entrega, {
                        'estado': 'BLOQUEO_CANCELADO',
                        'motivo_cancelacion': 'PESO_NO_CONFIRMADO',
                        'fecha_cancelacion_pc': fecha,
                        'seguro_ordenado': 'ABIERTA',
                        'cierre_fisico_verificado': False})
            elif topico == PAQUETE and texto == 'DEPOSITO_DETECTADO':
                if self.entrega is not None:
                    return
                peso = self.peso_reciente(ahora)
                base = None
                incremento = None
                fuente = 'SIN_REFERENCIA'
                detalle = self.detalle_deposito
                self.detalle_deposito = None  # consumir una sola vez
                if detalle and 0 <= ahora - detalle[1] <= VIGENCIA_DETALLE_S:
                    pesos = detalle[0]
                    base = pesos['peso_base_g']
                    peso = pesos['peso_total_g']
                    incremento = pesos['peso_paquete_estimado_g']
                    fuente = 'HX711_FIRMWARE'
                elif peso is not None and self.base is not None and peso - self.base >= 20:
                    # Compatibilidad con firmware V3.4; referencia observada por MQTT.
                    base = self.base
                    incremento = round(peso - base, 2)
                    fuente = 'ESTIMACION_MONITOR'
                id_entrega = uuid.uuid4().hex
                vinculo = visita_activa(self.contexto_sesion, ahora)
                asociacion = 'COINCIDENCIA_EN_VISITA_ACTIVA' if vinculo else 'SIN_VINCULO'
                if detalle and fuente == 'HX711_FIRMWARE':
                    vid = detalle[0].get('visita_id')
                    if (vid and self.contexto_sesion and vid.startswith(self.contexto_sesion + '_')
                            and self.estados['seguro_ordenado'] == 'ABIERTA'):
                        vinculo = vid
                        asociacion = 'VINCULO_CONTROLADOR_V5'
                self.agregar('entregas', id_entrega, {
                    'visita_id': vinculo,
                    'asociacion_visita': asociacion,
                    'estado': 'DEPOSITO_DETECTADO', 'fecha_pc': fecha,
                    'peso_total_g': peso, 'peso_paquete_estimado_g': incremento,
                    'peso_base_g': base, 'fuente_peso': fuente,
                    'seguro_ordenado': self.estados['seguro_ordenado'],
                    'cierre_fisico_verificado': False})
                # Solo asociar un futuro cierre si observamos el seguro abierto.
                if self.estados['seguro_ordenado'] == 'ABIERTA':
                    self.entrega = id_entrega


def main():
    import firebase_admin
    from firebase_admin import firestore
    import paho.mqtt.client as mqtt

    app = firebase_admin.initialize_app()
    if app.project_id != PROYECTO:
        raise SystemExit('Credenciales de otro proyecto; no se escribiran datos.')
    db = firestore.client()
    monitor = Monitor(os.getenv('SAFEDROP_V42_INICIO'))
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                          client_id='safedrop_monitor_firebase')

    def on_connect(c, u, flags, reason_code, properties):
        monitor.conexion(False)
        if reason_code.is_failure:
            print('Error MQTT:', reason_code, flush=True)
            return
        c.subscribe([(t, 0) for t in SUSCRIPCIONES])

    def on_subscribe(c, u, mid, reason_codes, properties):
        if len(reason_codes) != len(SUSCRIPCIONES) or any(x.is_failure for x in reason_codes):
            print('Error de suscripcion MQTT', flush=True)
            return
        monitor.conexion(True)
        print('MQTT conectado. Esperando lecturas y eventos...', flush=True)

    def on_disconnect(c, u, flags, reason_code, properties):
        monitor.conexion(False)
        print('MQTT desconectado', flush=True)

    def on_message(c, u, msg):
        try:
            if len(msg.payload) > 16384:
                return
            monitor.mensaje(msg.topic, msg.payload.decode('utf-8').strip(), msg.retain)
        except (ValueError, UnicodeError, OverflowError):
            print('Mensaje invalido ignorado:', msg.topic, flush=True)

    cliente.on_connect = on_connect
    cliente.on_subscribe = on_subscribe
    cliente.on_disconnect = on_disconnect
    cliente.on_message = on_message
    cliente.reconnect_delay_set(min_delay=1, max_delay=30)
    broker = os.environ.get('SAFEDROP_BROKER_IP', '127.0.0.1')
    print('=== SAFEDROP - MONITOR FIREBASE V3 ===', flush=True)
    print('Proyecto:', app.project_id, '| Broker:', broker, flush=True)
    cliente.connect(broker, 1883, keepalive=60)
    cliente.loop_start()
    siguiente = time.monotonic() + 10
    revision_guardada = -1
    siguiente_estado = 0
    reintento = 0
    try:
        while True:
            ahora = time.monotonic()
            if ahora < reintento:
                time.sleep(0.25)
                continue
            try:
                # Un solo hilo escribe en Firebase; callback MQTT no espera la nube.
                with monitor.mutex:
                    evento = monitor.cola[0] if monitor.cola else None
                    revision = monitor.revision
                    estado = dict(monitor.estados)
                    datos = captura(monitor.lecturas, ahora)
                if evento:
                    coleccion, identificador, contenido = evento
                    db.collection(coleccion).document(identificador).set({
                        **contenido, 'equipo': '09', 'fecha': firestore.SERVER_TIMESTAMP},
                        merge=True, retry=None, timeout=15)
                    with monitor.mutex:
                        monitor.cola.popleft()
                    print('Firebase:', coleccion, contenido['estado'], flush=True)
                if (revision != revision_guardada and ahora >= siguiente_estado) or ahora >= siguiente:
                    db.collection('estado_actual').document('dispositivos').set({
                        **estado, 'equipo': '09', 'fecha': firestore.SERVER_TIMESTAMP},
                        retry=None, timeout=15)
                    revision_guardada = revision
                    siguiente_estado = ahora + 5
                if ahora >= siguiente:
                    siguiente = ahora + INTERVALO_S
                    if estado['mqtt_conectado'] and datos is not None:
                        datos.update({'equipo': '09', 'fecha_pc': datetime.now(timezone.utc),
                                      'fecha': firestore.SERVER_TIMESTAMP})
                        lote = db.batch()
                        lote.set(db.collection('estado_actual').document('sensores'), datos)
                        lote.set(db.collection('sensores').document(), datos)
                        lote.commit(retry=None, timeout=15)
                        print('Firebase: sensores guardados correctamente', flush=True)
                        print({k: datos[k] for k in TOPICOS.values()}, flush=True)
                    else:
                        print('Sin lecturas recientes; no se guardan sensores.', flush=True)
            except Exception as exc:
                print('Error Firebase:', type(exc).__name__, str(exc), flush=True)
                print('Reintentando en 15 segundos. El control sigue independiente.', flush=True)
                reintento = time.monotonic() + 15
            time.sleep(0.1 if evento else 0.25)
    except KeyboardInterrupt:
        print('\nMonitor detenido', flush=True)
    finally:
        cliente.disconnect()
        cliente.loop_stop()
        with monitor.mutex:
            if monitor.cola:
                print('AVISO: eventos pendientes en memoria:', len(monitor.cola), flush=True)


if __name__ == '__main__':
    main()
