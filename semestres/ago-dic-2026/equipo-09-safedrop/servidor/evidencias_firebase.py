# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Sincronizar visitas y evidencias con Firestore.
# Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA V4
# Archivo: evidencias_firebase.py
# Objetivo: Sincronizar evidencias de ensayo y consultar galeria privada.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
"""No controla hardware ni autoriza QR. Solo ensayos consentidos."""
import argparse
import hashlib
import html
import json
import math
import os
import re
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent / 'resultados_visitas_v4_local'
PROYECTO = 'safedrop-19a51'
VISITAS = 'visitas_v4_ensayo'
FOTOS = 'evidencias_v4_ensayo'
RUN = r'[0-9]{8}T[0-9]{6}_[0-9a-f]{6}'
VISITA = r'[0-9a-f]{10}'
FOTO_ID = RUN + '_' + VISITA + r'_0[1-5]'
from qr_ensayo import RESULTADOS
from qr_validacion import RESULTADOS_V42
from autorizacion_qr import RESULTADOS_V50
from control_servo import ESTADOS
from rendimiento import MAX_JPG
INTERVALO_SUBIDA = 5
INTERVALO_GALERIA = 20


def coincide(patron, valor):
    return isinstance(valor, str) and re.fullmatch(patron, valor) is not None


def fecha(valor):
    dt = datetime.fromisoformat(valor)
    if dt.tzinfo is None:
        raise ValueError('Fecha sin zona horaria')
    return dt


def preparar(carpeta, archivo):
    """Construye documentos permitidos; no sube rutas locales ni QR."""
    run = carpeta.name
    if not coincide(RUN, run) or archivo.parent != carpeta:
        raise ValueError('Sesion invalida')
    if archivo.is_symlink() or archivo.stat().st_size > 32768:
        raise ValueError('JSON invalido')
    v = json.loads(archivo.read_text(encoding='utf-8'))
    vid = v['id']
    if not coincide(VISITA, vid) or archivo.name != vid + '.json':
        raise ValueError('Visita invalida')
    if v['estado'] not in ('ACTIVA', 'FINALIZADA', 'DETENIDA'):
        raise ValueError('Estado invalido')
    if not isinstance(v['fotos'], list) or len(v['fotos']) > 5:
        raise ValueError('Cantidad invalida')
    id_visita = run + '_' + vid
    modo = v.get('modo_qr', 'ENSAYO')
    if modo not in ('ENSAYO', 'V42', 'V50'):
        raise ValueError('Modo QR invalido')
    items, imagenes = [], {}
    for f in v['fotos']:
        personas = f['personas']
        confianza = f['confianzas_pct']
        qr = f['qr']
        if (type(personas) is not int or not 0 <= personas <= 300
                or type(qr) is not bool or not isinstance(confianza, list)
                or len(confianza) != personas
                or any(type(x) not in (float, int) or not math.isfinite(x)
                       or not 0 <= x <= 100 for x in confianza)):
            raise ValueError('Resultado IA invalido')
        item = {'hora': fecha(f['hora']), 'personas': personas,
                'confianzas_pct': confianza, 'qr_detectado': qr}
        decision = f.get('resultado_qr_ensayo', 'NO_EVALUADO')
        if not isinstance(decision, str) or decision not in RESULTADOS:
            raise ValueError('Decision QR invalida')
        item['resultado_qr_ensayo'] = decision
        if modo == 'V42':
            decision42 = f.get('resultado_qr_v42', 'NO_EVALUADO')
            if not isinstance(decision42, str) or decision42 not in RESULTADOS_V42:
                raise ValueError('Decision V42 invalida')
            if decision42 == 'AUTORIZADO_V42_SIN_APERTURA' and not qr:
                raise ValueError('Autorizacion sin QR')
            item['resultado_qr_v42'] = decision42
        if modo == 'V50':
            d50 = f.get('resultado_qr_v50', 'NO_EVALUADO')
            acc = f.get('actuacion_v50', 'NO_SOLICITADA')
            if not isinstance(d50,str) or d50 not in RESULTADOS_V50 or not isinstance(acc,str) or acc not in ESTADOS | {'PENDIENTE'}:
                raise ValueError('Resultado V5 invalido')
            if (d50 == 'AUTORIZADO_V50' and not qr) or (d50 != 'AUTORIZADO_V50' and acc != 'NO_SOLICITADA'):
                raise ValueError('Actuacion sin autorizacion')
            item.update(resultado_qr_v50=d50, actuacion_v50=acc)
        ruta = f.get('archivo')
        # Defensa adicional: no subir imagenes con QR reconocido.
        if ruta and not qr:
            nombre = Path(ruta).name
            if (not coincide(vid + r'_0[1-5]\.jpg', nombre)
                    or ruta != run + '/' + nombre):
                raise ValueError('Ruta JPG invalida')
            jpg = carpeta / nombre
            if jpg.is_symlink() or not 0 < jpg.stat().st_size <= MAX_JPG:
                raise ValueError('JPG excede limite o no es regular')
            datos = jpg.read_bytes()
            if not (len(datos) <= MAX_JPG and datos.startswith(b'\xff\xd8')
                    and datos.endswith(b'\xff\xd9')):
                raise ValueError('JPG invalido')
            ident = run + '_' + jpg.stem
            if ident in imagenes:
                raise ValueError('Fotografia duplicada')
            item['foto_id'] = ident
            imagenes[ident] = {'visita_id': id_visita, 'hora': item['hora'],
                               'jpeg': datos, 'bytes': len(datos),
                               'equipo': '09', 'ensayo': True}
        items.append(item)
    doc = {'inicio': fecha(v['inicio']), 'estado': v['estado'],
           'fotos': items, 'cantidad_imagenes': len(imagenes),
           'equipo': '09', 'ensayo': True,
           'qr_autorizado_ensayo': any(i['resultado_qr_ensayo'] == 'AUTORIZADO_ENSAYO' for i in items)}
    if modo == 'V42':
        doc['modo_qr'] = modo
        doc['qr_autorizado_v42'] = any(i.get('resultado_qr_v42') == 'AUTORIZADO_V42_SIN_APERTURA' for i in items)
        doc['actuacion'] = 'DESHABILITADA'
    if modo == 'V50':
        doc['modo_qr'] = modo
        doc['qr_autorizado_v50'] = any(i.get('resultado_qr_v50') == 'AUTORIZADO_V50' for i in items)
        doc['actuacion'] = next((i['actuacion_v50'] for i in items if i.get('resultado_qr_v50') == 'AUTORIZADO_V50'), 'NO_SOLICITADA')
    return id_visita, doc, imagenes


def conectar():
    import firebase_admin
    from firebase_admin import firestore
    ruta = Path(os.getenv('GOOGLE_APPLICATION_CREDENTIALS') or
                Path.home() / 'SafeDrop_privado' / 'firebase_key.json')
    if json.loads(ruta.read_text(encoding='utf-8'))['project_id'] != PROYECTO:
        raise ValueError('La credencial no pertenece a SafeDrop')
    from firebase_admin import credentials
    app = firebase_admin.initialize_app(credentials.Certificate(str(ruta)),
                                        {'projectId': PROYECTO})
    return firestore.client(app)


def sincronizar_archivo(db, carpeta, archivo, hashes, fotos_confirmadas):
    """No repetir escrituras de fotos ya confirmadas en esta ejecucion.
    Actualizar cache solo despues del commit; un fallo se reintenta completo."""
    huella = hashlib.sha256(archivo.read_bytes()).digest()
    if hashes.get(archivo.name) == huella:
        return None
    ident, doc, imagenes = preparar(carpeta, archivo)
    lote = db.batch()
    nuevas = {}
    for fid, imagen in imagenes.items():
        firma = (hashlib.sha256(imagen['jpeg']).digest(), imagen['hora'], imagen['visita_id'])
        if fotos_confirmadas.get(fid) != firma:
            lote.set(db.collection(FOTOS).document(fid), imagen)
            nuevas[fid] = firma
    lote.set(db.collection(VISITAS).document(ident), doc)
    lote.commit(timeout=10)
    fotos_confirmadas.update(nuevas)
    hashes[archivo.name] = huella
    return ident, doc, len(nuevas)


def sincronizar(db, sesion):
    if not coincide(RUN, sesion):
        raise ValueError('Usa el nombre exacto de la carpeta de sesion')
    carpeta = BASE / sesion
    if not carpeta.is_dir() or carpeta.is_symlink():
        raise ValueError('No existe la sesion local')
    hashes = {}
    fotos_confirmadas = {}
    print('Sincronizando solamente la sesion:', sesion, flush=True)
    while True:
        # No limitar a los primeros diez nombres: impedir que nuevas visitas
        # queden fuera. Las huellas evitan reescribir JSON sin cambios.
        for archivo in sorted(carpeta.glob('*.json')):
            try:
                resultado = sincronizar_archivo(db, carpeta, archivo, hashes, fotos_confirmadas)
                if resultado is not None:
                    ident, doc, nuevas = resultado
                    print('Firebase OK:', ident, doc['estado'],
                          doc['cantidad_imagenes'], 'imagenes | nuevas o modificadas:', nuevas, flush=True)
            except Exception as exc:
                print('Sincronizacion pendiente:', type(exc).__name__,
                      '(se reintentara)', flush=True)
        time.sleep(INTERVALO_SUBIDA)


def texto(valor):
    return html.escape(str(valor), quote=True)


def pagina(db):
    # Solo metadatos: los JPEG se solicitan por separado.
    partes = ['<!doctype html><html lang="es"><meta charset="utf-8">',
              '<meta http-equiv="refresh" content="20">',
              '<meta name="viewport" content="width=device-width,initial-scale=1">',
              '<title>SafeDrop IA | Evidencias Firebase</title>',
              '<style>body{font:16px system-ui;background:#0d1725;color:#e8f2fc;'
              'max-width:1100px;margin:32px auto;padding:0 18px}'
              'section{background:#192a3b;border:1px solid #33475b;'
              'padding:18px;border-radius:12px;margin:16px 0}'
              '.fotos{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));'
              'gap:16px}img{display:block;width:100%;max-width:320px;border-radius:8px}'
              'small{color:#b6ccdf}h1{color:#7dd3fc}</style>',
              '<h1>SafeDrop IA | Evidencias Firebase</h1>',
              '<p>Ensayo V4 sin apertura automatica. Ultimas 10 visitas. '
              'Actualizacion cada 20 segundos.</p>']
    visitas = list(db.collection(VISITAS).order_by(
        'inicio', direction='DESCENDING').limit(10).stream(timeout=10))
    if not visitas:
        partes.append('<p>Todavia no hay visitas sincronizadas.</p>')
    for snap in visitas:
        v = snap.to_dict()
        partes.append('<section><h2>Visita ' + texto(snap.id) + '</h2><p>'
                      + texto(v['inicio']) + ' | ' + texto(v['estado'])
                      + '</p><div class="fotos">')
        for f in v['fotos'][:5]:
            partes.append('<div>')
            fid = f.get('foto_id')
            if coincide(FOTO_ID, fid) and not f.get('qr_detectado'):
                partes.append('<img loading="lazy" alt="Evidencia IA" src="/foto/'
                              + fid + '">')
            else:
                partes.append('<p>Imagen no conservada</p>')
            partes.append('<small>' + texto(f['hora']) + ' | '
                          + texto(f['personas']) + ' persona(s) | '
                          + ('QR detectado' if f.get('qr_detectado') else 'Sin QR')
                          + '</small></div>')
        partes.append('</div></section>')
    partes.append('</html>')
    return ''.join(partes).encode('utf-8')


def galeria(db):
    class Handler(BaseHTTPRequestHandler):
        def respuesta(self, codigo, datos, tipo):
            self.send_response(codigo)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(datos)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(datos)

        def do_GET(self):
            if self.headers.get('Host') not in ('127.0.0.1:8082', 'localhost:8082'):
                self.send_error(403)
                return
            try:
                if self.path == '/':
                    datos = pagina(db)
                    self.respuesta(200, datos, 'text/html; charset=utf-8')
                elif self.path.startswith('/foto/'):
                    ident = self.path.removeprefix('/foto/')
                    if not coincide(FOTO_ID, ident):
                        self.send_error(404)
                        return
                    snap = db.collection(FOTOS).document(ident).get(timeout=10)
                    datos = snap.to_dict().get('jpeg') if snap.exists else None
                    if not isinstance(datos, bytes) or not 0 < len(datos) <= MAX_JPG:
                        self.send_error(404)
                        return
                    self.respuesta(200, datos, 'image/jpeg')
                else:
                    self.send_error(404)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:
                print('Consulta Firebase:', type(exc).__name__, flush=True)
                self.send_error(503, 'Firebase no disponible')

    with HTTPServer(('127.0.0.1', 8082), Handler) as servidor:
        print('Galeria privada: http://127.0.0.1:8082/', flush=True)
        servidor.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('modo', choices=['subir', 'galeria'])
    parser.add_argument('--sesion')
    parser.add_argument('--consentimiento', action='store_true',
                        help='Solo pruebas consentidas con QR de ejemplo no validos')
    args = parser.parse_args()
    if args.modo == 'subir' and (not args.sesion or not args.consentimiento):
        parser.error('Subida requiere --sesion y --consentimiento')
    try:
        db = conectar()
        if args.modo == 'subir':
            sincronizar(db, args.sesion)
        else:
            galeria(db)
    except KeyboardInterrupt:
        print('Finalizado')


if __name__ == '__main__':
    main()
