# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Capturar visitas, detectar personas y validar pases QR.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA
# Archivo: captura_visitas.py
# Objetivo: Capturar visitas, detectar personas y validar pases QR.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
"""Captura de visitas y autorización QR. Solo --qr-v50 solicita apertura autenticada.
Los modos de validación no accionan el seguro. Ejecutar mediante el lanzador.
Los datos permanecen locales hasta sincronizarlos; --continuo mantiene la galería reciente."""
import argparse
import html
import ipaddress
import json
import os
import queue
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import requests
import paho.mqtt.client as mqtt
from ultralytics import YOLO
from pyzbar.pyzbar import decode, ZBarSymbol
from qr_ensayo import evaluar_qr
from qr_validacion import evaluar_v42
from autorizacion_qr import evaluar_v50
from control_servo import cargar_clave, solicitar, RESPUESTA, ACK
from vista_qr import Vista, iniciar as iniciar_vista
from historial import escribir_contexto, limpiar_contexto, guardar_autorizacion
from rendimiento import siguiente_captura, espacio_suficiente, jpeg_acotado
import re

PIR = 'safedrop/sensores/pir'
CMD = 'safedrop/camara/cmd'
FOTO = 'safedrop/camara/ia'
BASE = Path(__file__).resolve().parents[1] / 'resultados_visitas_v4_local'
MAX_FOTOS = 5
MAX_VISITAS = 10  # limite de galeria; limite de ejecucion solo sin --continuo
VENTANA_S = 100
ESPERA_FOTO_S = 35
INTERVALO_S = 2
ENFRIAMIENTO_S = 15
MAX_BMP = 230454
CONF = 0.25


def descargar(url, limite):
    with requests.Session() as sesion:
        sesion.trust_env = False
        restante = limite - time.monotonic()
        if restante <= 0:
            raise TimeoutError('visita vencida')
        with sesion.get(url, timeout=(min(5, restante), min(10, restante)),
                        stream=True, allow_redirects=False) as r:
            if r.status_code != 200:
                raise ValueError(f'HTTP {r.status_code}')
            datos = bytearray()
            for bloque in r.iter_content(8192):
                datos.extend(bloque)
                if len(datos) > MAX_BMP or time.monotonic() >= limite:
                    raise ValueError('BMP excede limite')
    if (len(datos) != MAX_BMP or datos[:2] != b'BM'
            or int.from_bytes(datos[2:6], 'little') != len(datos)):
        raise ValueError('BMP incompleto')
    imagen = cv2.imdecode(np.frombuffer(datos, dtype=np.uint8), cv2.IMREAD_COLOR)
    if imagen is None or imagen.shape[:2] != (240, 320):
        raise ValueError('resolucion inesperada')
    return imagen


def descargar_guia(ip):
    # Vista ligera de la V3.7: 96x72 BMP, sin publicar MQTT.
    limite = time.monotonic() + 3
    with requests.Session() as sesion:
        sesion.trust_env = False
        with sesion.get(f'http://{ip}/vista.bmp', timeout=(1, 1.5),
                        stream=True, allow_redirects=False) as r:
            if r.status_code != 200:
                raise ValueError('HTTP vista')
            datos = bytearray()
            for bloque in r.iter_content(4096):
                datos.extend(bloque)
                if len(datos) > 20790 or time.monotonic() >= limite:
                    raise ValueError('Vista excede limite')
    if len(datos) != 20790 or datos[:2] != b'BM' or int.from_bytes(datos[2:6], 'little') != len(datos):
        raise ValueError('BMP de vista invalido')
    img = cv2.imdecode(np.frombuffer(datos, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None or img.shape[:2] != (72, 96):
        raise ValueError('Resolucion de vista inesperada')
    return img


def publicar_vista(vista, imagen, modo):
    if vista.activa():
        ok, jpg = cv2.imencode('.jpg', imagen, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            vista.publicar(jpg.tobytes(), modo)


def analizar(modelo, imagen, imgsz=640):
    # No registrar ni imprimir contenido de los codigos.
    codigos = decode(imagen, symbols=[ZBarSymbol.QRCODE])
    if not codigos:
        ampliada = cv2.resize(imagen, None, fx=2, fy=2)
        codigos = decode(ampliada, symbols=[ZBarSymbol.QRCODE])
    if not codigos:
        # Ultimo intento: contraste local en gris, sin recortar el QR.
        gris = cv2.cvtColor(ampliada, cv2.COLOR_BGR2GRAY)
        contraste = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gris)
        codigos = decode(contraste, symbols=[ZBarSymbol.QRCODE])
    r = modelo.predict(source=imagen, classes=[0], conf=CONF,
                       imgsz=imgsz, device='cpu', verbose=False)[0]
    valores = [round(float(c.conf.item()) * 100, 2) for c in r.boxes]
    # No conservar ninguna imagen en la que se reconozca un QR.
    # Un QR no reconocido podria seguir siendo visible: usar solo pruebas
    # consentidas con codigos de ejemplo, nunca pases validos.
    return valores, [c.data.decode('utf-8', errors='replace') for c in codigos], None if codigos else r.plot()


def escribir_atomico(ruta, contenido):
    temporal = ruta.with_suffix(ruta.suffix + '.tmp')
    temporal.write_text(contenido, encoding='utf-8')
    temporal.replace(ruta)


def mostrar(visitas):
    # Solo IDs y nombres generados por este programa. No se muestran QR.
    partes = ['<!doctype html><html lang="es"><meta charset="utf-8">',
              '<meta http-equiv="refresh" content="3">',
              '<meta name="viewport" content="width=device-width,initial-scale=1">',
              '<title>SafeDrop IA | Visitas</title><style>body{font:16px system-ui;'
              'background:#101b2a;color:#eef4fa;max-width:1050px;margin:32px auto;'
              'padding:0 20px}section{background:#1b2b3b;padding:18px;border-radius:12px;'
              'margin:16px 0}.fotos{display:grid;grid-template-columns:repeat(auto-fit,'
              'minmax(200px,1fr));gap:14px}img{width:100%;border-radius:8px}'
              'small{color:#b8cedd}</style><h1>SafeDrop IA | Visitas</h1>'
              '<p>Ensayo local sin apertura automatica. Actualizacion cada 3 s.</p>']
    for v in reversed(visitas):
        partes.append('<section><h2>Visita ' + html.escape(v['id']) + '</h2><p>'
                      + html.escape(v['inicio'] + ' | ' + v['estado']) + '</p><div class="fotos">')
        for f in v['fotos']:
            partes.append('<div>')
            if f.get('archivo'):
                partes.append('<img alt="Evidencia IA" src="' + html.escape(f['archivo'], quote=True) + '">')
            else:
                partes.append('<p>Imagen no conservada</p>')
            partes.append('<small>' + html.escape(f["hora"] + ' | ' + str(f["personas"])
                          + ' persona(s) | QR: ' + ('detectado' if f["qr"] else 'no detectado'))
                          + '</small></div>')
        partes.append('</div></section>')
    partes.append('</html>')
    escribir_atomico(BASE / 'index.html', ''.join(partes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camara', required=True)
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument('--qr-ensayo', action='store_true', help='Validar solo pases de ensayo V4.1')
    modos.add_argument('--qr-v42', action='store_true', help='Validacion V4.2 sin apertura; base independiente')
    modos.add_argument('--qr-v50', action='store_true', help='Integracion supervisada V5.0')
    parser.add_argument('--sesion', help='ID nuevo de sesion asignado por el lanzador')
    parser.add_argument('--imgsz', type=int, choices=(416, 640), default=640, help='640 normal; 416 rapido experimental')
    parser.add_argument('--continuo', action='store_true', help='Sin limite de visitas por ejecucion; requiere supervision y limpieza de evidencias')
    args = parser.parse_args()
    clave_servo = cargar_clave() if args.qr_v50 else None
    if args.qr_v50 and os.getenv('SAFEDROP_V50') != 'SI':
        parser.error('Usa el modo integrado del lanzador')
    ip = str(ipaddress.IPv4Address(args.camara))
    BASE.mkdir(exist_ok=True)
    if not espacio_suficiente(BASE, Path.home()):
        raise SystemExit('Espacio insuficiente: libera al menos 100 MiB en las unidades de evidencias.')
    # Cada ejecucion usa un directorio nuevo. No borrar evidencias ajenas.
    global_run = args.sesion or (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + secrets.token_hex(3))
    if not re.fullmatch(r'[0-9]{8}T[0-9]{6}_[0-9a-f]{6}', global_run):
        parser.error('ID de sesion invalido')
    carpeta = BASE / global_run
    carpeta.mkdir()
    contexto_sesion = global_run if os.getenv('SAFEDROP_V42_INICIO') == global_run else None
    print('SESION:', global_run, flush=True)
    print('Modo continuo:', args.continuo, flush=True)
    print('Rendimiento | YOLO imgsz:', args.imgsz, '| camara 320x240', flush=True)
    visitas = []
    total_visitas = 0
    mostrar(visitas)
    print('Recepcion automatica supervisada' if args.qr_v50 else 'Validacion sin apertura.')
    print('Validacion sin apertura:', args.qr_v42)
    print('Validacion QR de ensayo:', args.qr_ensayo)
    print('Galeria: http://127.0.0.1:8081/ (servidor HTTP local separado)')
    modelo = YOLO('yolo11n.pt')
    eventos = queue.Queue(maxsize=100)
    respuestas_servo = queue.Queue(maxsize=16)
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='safedrop_visitas_v4')

    def conectado(c, u, flags, razon, props):
        if not razon.is_failure:
            c.subscribe([(PIR, 0), (FOTO, 0)] + ([(RESPUESTA,0),(ACK,0)] if args.qr_v50 else []))
            print('MQTT conectado; esperando movimiento nuevo', flush=True)

    def mensaje(c, u, m):
        if m.retain:
            return
        if m.topic in (RESPUESTA, ACK):
            try:
                respuestas_servo.put_nowait((m.topic,m.payload))
            except queue.Full:
                pass
            return
        try:
            eventos.put_nowait((time.monotonic(), m.topic, m.payload.decode('utf-8').strip()))
        except (queue.Full, UnicodeError):
            pass

    cliente.on_connect = conectado
    cliente.on_message = mensaje
    cliente.connect(os.getenv('SAFEDROP_BROKER_IP', '127.0.0.1'), 1883, 60)
    cliente.loop_start()
    visita = None
    anterior = None
    solicitud = None
    siguiente = 0
    fin = 0
    ultimo_fin = -1e20
    intentos = 0
    vio_persona = False
    ausentes = 0
    vista = Vista()
    servidor_vista = None
    siguiente_vista = 0
    token_vista = os.getenv('SAFEDROP_VISTA_TOKEN', '')

    def guardar():
        if visita:
            escribir_atomico(carpeta / (visita['id'] + '.json'),
                              json.dumps(visita, ensure_ascii=False, indent=2))
        mostrar(visitas)

    try:
        if token_vista:
            servidor_vista = iniciar_vista(vista, token_vista)
            print('Vista QR local habilitada (RAM).', flush=True)
        while True:
            ahora = time.monotonic()
            demanda_vista = vista.activa()
            if visita and (ahora >= fin or intentos >= MAX_FOTOS and solicitud is None
                           or vio_persona and ausentes >= 2):
                visita['estado'] = 'FINALIZADA'
                if contexto_sesion:
                    try:
                        limpiar_contexto(contexto_sesion)
                    except OSError:
                        print('Aviso: contexto local no limpiado; caducara.', flush=True)
                guardar()
                visita = None
                solicitud = None
                vista.limpiar()
                ultimo_fin = ahora
                if not args.continuo and total_visitas >= MAX_VISITAS:
                    print('Limite de 10 visitas por ensayo; finalizado.')
                    break
            if visita and solicitud and ahora >= solicitud[2]:
                print('Captura sin respuesta; no se autoriza nada.', flush=True)
                solicitud = None
                siguiente = ahora + INTERVALO_S
            if visita and solicitud is None and ahora >= siguiente and intentos < MAX_FOTOS:
                if cliente.is_connected():
                    if not espacio_suficiente(BASE, Path.home()):
                        print('Espacio insuficiente; captura detenida. No se borran evidencias.', flush=True)
                        break
                    ident = secrets.token_hex(6)
                    url = f'http://{ip}/ia/{ident}.bmp'
                    info = cliente.publish(CMD, 'IA:' + ident, qos=0, retain=False)
                    intentos += 1
                    if info.rc == mqtt.MQTT_ERR_SUCCESS:
                        solicitud = (url, ahora, min(fin, ahora + ESPERA_FOTO_S))
                        print(f'Visita {visita["id"]}: solicitud {intentos}/{MAX_FOTOS}', flush=True)
                    else:
                        siguiente = ahora + INTERVALO_S
            try:
                marca, topico, valor = eventos.get(timeout=.2)
            except queue.Empty:
                # No competir con las capturas de una visita activa.
                if demanda_vista and visita is None and time.monotonic() >= siguiente_vista:
                    try:
                        publicar_vista(vista, descargar_guia(ip), 'GUIA')
                    except Exception:
                        pass  # la interfaz caduca la imagen si no hay datos recientes
                    siguiente_vista = time.monotonic() + 1.5
                continue
            if topico == PIR and valor in ('0', '1'):
                pir = int(valor)
                if (anterior == 0 and pir == 1 and visita is None
                        and time.monotonic() - marca <= 5
                        and time.monotonic() >= ultimo_fin + ENFRIAMIENTO_S):
                    ahora = time.monotonic()
                    vista.limpiar()
                    visita = {'id': secrets.token_hex(5),
                              'inicio': datetime.now().astimezone().isoformat(timespec='seconds'),
                              'estado': 'ACTIVA', 'fotos': [], 'qr_autorizado_ensayo': False,
                              'qr_autorizado_v42': False, 'qr_autorizado_v50': False,
                              'modo_qr': 'V50' if args.qr_v50 else ('V42' if args.qr_v42 else 'ENSAYO')}
                    total_visitas += 1
                    visitas.append(visita)
                    if len(visitas) > MAX_VISITAS:
                        del visitas[:-MAX_VISITAS]
                    fin = ahora + VENTANA_S
                    if contexto_sesion:
                        try:
                            escribir_contexto(contexto_sesion, visita['id'], ahora, fin)
                        except OSError:
                            print('Aviso: no se pudo publicar contexto de visita.', flush=True)
                    siguiente = ahora + 3
                    intentos = 0
                    vio_persona = False
                    ausentes = 0
                    guardar()
                anterior = pir
            elif topico == FOTO and visita and solicitud:
                if valor != solicitud[0] or not solicitud[1] <= marca <= solicitud[2]:
                    continue
                limite = solicitud[2]
                inicio_captura = solicitud[1]
                solicitud = None
                correcta = False
                try:
                    inicio_descarga = time.monotonic()
                    imagen = descargar(valor, limite)
                    fin_descarga = time.monotonic()
                    if demanda_vista:
                        try:
                            publicar_vista(vista, imagen, 'CAPTURA')
                        except Exception:
                            pass  # la vista nunca impide la validacion QR
                    inicio_ia = time.monotonic()
                    confianzas, codigos, anotada = analizar(modelo, imagen, args.imgsz)
                    fin_ia = time.monotonic()
                    qr = bool(codigos)
                    decision = 'NO_EVALUADO'
                    if args.qr_ensayo:
                        try:
                            decision = evaluar_qr(codigos, visita['qr_autorizado_ensayo'])
                        except Exception:
                            decision = 'ERROR_VALIDACION'
                        if decision == 'AUTORIZADO_ENSAYO':
                            visita['qr_autorizado_ensayo'] = True
                    decision_v42 = 'NO_EVALUADO'
                    if args.qr_v42:
                        try:
                            decision_v42 = evaluar_v42(codigos, visita['qr_autorizado_v42'])
                        except Exception:
                            decision_v42 = 'ERROR_VALIDACION'
                        if decision_v42 == 'AUTORIZADO_V42_SIN_APERTURA':
                            visita['qr_autorizado_v42'] = True
                    decision_v50 = 'NO_EVALUADO'
                    estado_servo = 'NO_SOLICITADA'
                    if args.qr_v50:
                        try:
                            decision_v50 = evaluar_v50(codigos, visita['qr_autorizado_v50'])
                        except Exception:
                            decision_v50 = 'ERROR_VALIDACION'
                        if decision_v50 == 'AUTORIZADO_V50':
                            visita['qr_autorizado_v50'] = True
                    del codigos
                    foto = {'hora': datetime.now().astimezone().isoformat(timespec='seconds'),
                            'personas': len(confianzas), 'confianzas_pct': confianzas, 'qr': qr,
                            'resultado_qr_ensayo': decision}
                    if args.qr_v42:
                        foto['resultado_qr_v42'] = decision_v42
                    if args.qr_v50:
                        foto['resultado_qr_v50'] = decision_v50
                        foto['actuacion_v50'] = estado_servo
                    # Solo el QR V4.2/V5 que acaba de consumirse; no guardar
                    # codigos ajenos, rechazados o aun utilizables por esta via.
                    if decision_v42 == 'AUTORIZADO_V42_SIN_APERTURA' or decision_v50 == 'AUTORIZADO_V50':
                        try:
                            ok, jpg = cv2.imencode('.jpg', imagen, [cv2.IMWRITE_JPEG_QUALITY, 90])
                            if not ok:
                                raise ValueError('JPEG')
                            guardar_autorizacion(global_run, visita['id'], intentos, jpg.tobytes())
                            print('Foto de autorizacion guardada solo localmente.', flush=True)
                        except (OSError, ValueError, cv2.error) as exc:
                            print('Respaldo QR local no guardado:', type(exc).__name__, flush=True)
                    if anotada is not None:
                        nombre = f'{visita["id"]}_{intentos:02d}.jpg'
                        def codificar(calidad):
                            ok, jpg = cv2.imencode('.jpg', anotada,
                                                   [cv2.IMWRITE_JPEG_QUALITY, calidad])
                            return jpg.tobytes() if ok else None
                        datos = jpeg_acotado(codificar)
                        if datos is None:
                            print('JPEG excede limite; se conserva el evento sin imagen.', flush=True)
                        else:
                            try:
                                ruta = carpeta / nombre
                                temporal = ruta.with_suffix('.jpg.tmp')
                                temporal.write_bytes(datos)
                                temporal.replace(ruta)
                                foto['archivo'] = global_run + '/' + nombre
                            except OSError:
                                print('JPEG no guardado; se conserva el evento si hay espacio.', flush=True)
                    visita['fotos'].append(foto)
                    if decision_v50 == 'AUTORIZADO_V50':
                        # Persistir la autorizacion consumida antes de intentar mover el seguro.
                        foto['actuacion_v50'] = 'PENDIENTE'
                        guardar()
                        if time.monotonic() < fin:
                            try:
                                estado_servo = solicitar(cliente, respuestas_servo, clave_servo, global_run+'_'+visita['id'])
                            except Exception:
                                estado_servo = 'ERROR_MQTT'
                        foto['actuacion_v50'] = estado_servo
                        print('Actuacion del seguro:', estado_servo, flush=True)
                    if confianzas:
                        vio_persona = True
                        ausentes = 0
                    elif vio_persona:
                        ausentes += 1
                    guardar()
                    correcta = True
                    print(f'Tiempos: espera={inicio_descarga-inicio_captura:.2f}s | descarga={fin_descarga-inicio_descarga:.2f}s | QR+YOLO={fin_ia-inicio_ia:.2f}s | total={time.monotonic()-inicio_captura:.2f}s', flush=True)
                    print(f"IA: {len(confianzas)} persona(s), QR: {decision_v50 if args.qr_v50 else (decision_v42 if args.qr_v42 else decision)}; {estado_servo if args.qr_v50 else 'SIN APERTURA'}", flush=True)
                except Exception as exc:
                    print('Error de captura:', type(exc).__name__, str(exc), flush=True)
                siguiente = siguiente_captura(inicio_captura, time.monotonic(), correcta)
    except KeyboardInterrupt:
        print('Ensayo detenido.')
    finally:
        if contexto_sesion:
            try:
                limpiar_contexto(contexto_sesion)
            except OSError:
                pass
        if visita:
            visita['estado'] = 'DETENIDA'
            guardar()
        cliente.disconnect()
        cliente.loop_stop()
        vista.limpiar()
        if servidor_vista is not None:
            servidor_vista.shutdown()
            servidor_vista.server_close()


if __name__ == '__main__':
    main()
