# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Compartir consultas y funciones de la interfaz.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA
# Archivo: dashboard_base.py
# Objetivo: Servir panel HTTP local, Firestore y generacion de pases QR.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# SafeDrop - Equipo 09 | Sistemas Programables
# Dashboard V2: consulta Firestore, evidencias locales y pases QR SQLite. No publica MQTT.
import json
import io
import secrets
import ipaddress
from pathlib import Path
import math
import os
import time
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler

PROYECTO = 'safedrop-19a51'
HOST, PORT = '127.0.0.1', 8080
ESTADO_S, HISTORIAL_S = 30, 120
COLECCIONES = {'sensores': 12, 'entregas': 20, 'autorizaciones': 20, 'eventos_ia': 20}
BASE = Path(__file__).resolve().parents[1] / 'servidor'
ORIGENES = {f'http://{HOST}:{PORT}', f'http://localhost:{PORT}'}


def normalizar(valor):
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {k: normalizar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [normalizar(v) for v in valor]
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return None


def documento(snap):
    return {'id': snap.id, **normalizar(snap.to_dict() or {})} if snap.exists else None


class Consulta:
    def __init__(self, db, reloj=time.monotonic):
        self.db, self.reloj = db, reloj
        self.cache = {}
        self.proxima = {}
        self.errores = {}

    def cargar(self, clave, intervalo, funcion):
        ahora = self.reloj()
        if ahora >= self.proxima.get(clave, -1):
            # Limitar consultas aun en caso de fallo o recarga del navegador.
            self.proxima[clave] = ahora + intervalo
            try:
                datos = funcion()
                self.cache[clave] = {'datos': datos, 'consulta': datetime.now(timezone.utc).isoformat()}
                self.errores.pop(clave, None)
            except Exception as exc:
                self.errores[clave] = 'No se pudo consultar Firestore. Se conserva el ultimo resultado disponible.'
                print('Error de consulta:', clave, type(exc).__name__, flush=True)
        resultado = self.cache.get(clave, {'datos': None, 'consulta': None})
        return {**resultado, 'error': self.errores.get(clave)}

    def estado(self):
        return {n: documento(self.db.collection('estado_actual').document(n).get(retry=None, timeout=8))
                for n in ('sensores', 'dispositivos')}

    def historial(self, nombre, limite):
        consulta = self.db.collection(nombre).order_by('fecha_pc', direction='DESCENDING').limit(limite)
        return [documento(s) for s in consulta.stream(retry=None, timeout=8)]

    def datos(self):
        return {'estado': self.cargar('estado', ESTADO_S, self.estado),
                **{n: self.cargar(n, HISTORIAL_S if n == 'sensores' else 300, lambda n=n, l=l: self.historial(n, l))
                   for n, l in COLECCIONES.items()},
                'servidor_fecha': datetime.now(timezone.utc).isoformat()}


def camara_url():
    try:
        ip = ipaddress.IPv4Address(os.environ.get('SAFEDROP_CAMARA_IP', '').strip())
        return f'http://{ip}/' if ip.is_private and not ip.is_loopback and not ip.is_unspecified else None
    except ValueError:
        return None


def evidencia(nombre):
    if nombre not in ('original', 'resultado'):
        return None
    ruta = BASE / 'resultados_ia_local' / (nombre + '.jpg')
    try:
        with ruta.open('rb') as archivo:
            datos = archivo.read(2_000_001)
            fecha = datetime.fromtimestamp(os.fstat(archivo.fileno()).st_mtime, timezone.utc).isoformat()
        if len(datos) > 2_000_000 or not datos.startswith(b'\xff\xd8') or not datos.endswith(b'\xff\xd9'):
            return None
        return datos, fecha
    except OSError:
        return None


def generar_pase():
    # Importar el MISMO modulo utilizado por el servidor QR; no duplicar SQLite.
    import qrcode
    from qr_autorizacion_http import crear_pase
    codigo, vence = crear_pase(minutos=30)
    imagen = io.BytesIO()
    qrcode.make(codigo).save(imagen, format='PNG')
    return imagen.getvalue(), datetime.fromtimestamp(vence, timezone.utc).isoformat()


HTML = r'''<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SafeDrop IA | Centro de monitoreo</title>
<style>
:root{color-scheme:dark;--bg:#0d1420;--panel:#162233;--line:#293a4f;--txt:#e9f0f7;--muted:#9caec2;--cyan:#39c4df;--green:#60d9a6;--amber:#f8c77c;--red:#ffa0a0}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.5 system-ui,sans-serif}header{border-bottom:1px solid var(--line);background:#101b2a;padding:20px 5%;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}.brand{display:flex;gap:12px;align-items:center}.logo{background:#123b4c;color:var(--cyan);border:1px solid #25627a;width:48px;height:48px;border-radius:12px;display:grid;place-items:center;font-weight:800;letter-spacing:-1px}h1,h2,p{margin:0}h1{font-size:24px;letter-spacing:-.7px}h2{font-size:16px;font-weight:650}small,.muted{color:var(--muted);font-size:12px}main{max-width:1440px;margin:auto;padding:28px 5% 45px}.top{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px}.top h2{font-size:25px;letter-spacing:-.5px}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.card,.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:17px;min-width:0}.label{font-size:12px;color:var(--muted);font-weight:600}.value{font-size:25px;font-weight:700;letter-spacing:-.6px;margin:8px 0 4px;overflow-wrap:anywhere}.status{font-size:12px;color:var(--muted)}.good{color:var(--green)}.warn{color:var(--amber)}.bad{color:var(--red)}.section{margin:26px 0 10px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}.twocol{display:grid;grid-template-columns:1fr 1fr;gap:14px}.panel h2{margin-bottom:8px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;text-align:left}th{color:var(--muted);font-weight:500;font-size:11px;white-space:nowrap}td,th{padding:11px 8px;border-bottom:1px solid var(--line)}tr:last-child td{border-bottom:0}td{overflow-wrap:anywhere}.pill{display:inline-block;padding:3px 8px;border:1px solid var(--line);border-radius:6px;font-size:11px;font-weight:650;white-space:nowrap}.pill.good{background:#15382f}.pill.warn{background:#44341e}.pill.bad{background:#44272e}.toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}button,a.btn,select{font:inherit;color:var(--txt);background:#213449;border:1px solid #38536e;border-radius:7px;padding:8px 12px;cursor:pointer;text-decoration:none}button:hover,a.btn:hover{background:#2b465f}button:disabled{opacity:.55;cursor:wait}.primary{background:#18566b;border-color:#2d8198}.notice{border-left:3px solid var(--amber);background:#29271f;padding:12px 14px;margin-bottom:18px;border-radius:5px;color:var(--amber);font-size:13px}.hidden{display:none}.chart{height:215px;width:100%;display:block;margin-top:10px}.chart text{font:11px system-ui;fill:var(--muted)}.foot{margin-top:22px;border-top:1px solid var(--line);padding-top:14px;color:var(--muted);font-size:12px}.count{font-size:12px;color:var(--muted)}@media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.twocol{grid-template-columns:1fr}}@media(max-width:420px){main{padding:18px 12px}.card,.panel{padding:12px}.value{font-size:21px}}

:root{--bg:#0b1220;--panel:#131f30;--line:#25384d;--cyan:#45d2e7}header{position:sticky;top:0;z-index:5;background:#101b2a}main{padding-top:22px}.nav{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 24px;border-bottom:1px solid var(--line);padding-bottom:12px}.nav button{background:transparent;border-color:transparent;color:var(--muted)}.nav button.active{background:#153c4c;color:var(--cyan);border-color:#296177}.hero{background:linear-gradient(120deg,#143241,#152337 60%);padding:24px;border-radius:14px;border:1px solid #285364;margin-bottom:18px}.hero h2{font-size:27px}.hero p{margin-top:6px}.eyebrow{color:var(--cyan);font-size:11px;font-weight:700;letter-spacing:1.4px;text-transform:uppercase}.summary .value{font-size:30px}.summary .card{border-top:2px solid #2c9db0}.view[hidden]{display:none}.actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}.imagebox{background:#090f19;min-height:210px;display:grid;place-items:center;border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-top:14px}.imagebox img{max-width:100%;max-height:420px;object-fit:contain}.qrbox img{width:min(320px,100%);background:white;padding:12px;image-rendering:pixelated}[hidden]{display:none!important}.field{display:grid;gap:4px;color:var(--muted);font-size:12px}input{font:inherit;background:#18283b;color:var(--txt);border:1px solid #38536e;border-radius:7px;padding:8px}.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin:12px 0}.wide{margin-top:14px}.panel p{line-height:1.6}.brand .logo{font-size:18px}.subhead{margin:0 0 14px}.subhead h2{font-size:23px}.smallnote{margin-top:12px;color:var(--muted);font-size:12px}.hero .eyebrow{margin-bottom:5px}.foot a{color:var(--cyan)}@media(max-width:600px){header{position:static}.hero{padding:17px}.nav button{padding:7px}.value{font-size:21px}}
</style></head><body><header><div class="brand"><div class="logo" aria-hidden="true">SD</div><div><h1>SafeDrop IA</h1><small>Equipo 09 · Sistemas Programables</small></div></div><div class="toolbar"><span id="conexion" class="muted" role="status">Conectando a Firestore…</span><button id="actualizar" class="primary">Actualizar</button></div></header>
<main><nav class="nav" aria-label="Secciones"><button class="active" data-view="resumen">Resumen</button><button data-view="vision">Cámara e IA</button><button data-view="pases">Pases QR</button><button data-view="historial">Historial y exportación</button></nav>
<div class="toolbar" style="justify-content:space-between;margin-bottom:12px"><span class="eyebrow">Centro de monitoreo · V2</span><span id="ultima" class="muted">Sin consulta todavía</span></div><div id="aviso" class="notice hidden" role="status"></div>
<section class="view" id="view-resumen"><div class="hero"><div class="eyebrow">Sistema de recepción inteligente</div><h2>Estado de SafeDrop</h2><p class="muted">Sensores, seguridad y entregas del prototipo en una sola interfaz local.</p></div><div class="grid summary" id="resumen"></div>
<div class="section"><h2>Sensores</h2><span class="count" id="fechaSensores">Última muestra: —</span></div><div class="grid" id="sensores"></div>
<div class="section"><h2>Dispositivos</h2><span class="count" id="fechaDispositivos">Último reporte: —</span></div><div class="grid" id="dispositivos"></div>
<div class="section"><h2>Historial y entregas</h2><span class="count">Últimos registros disponibles · No son totales históricos</span></div>
<div class="twocol"><section class="panel"><div class="toolbar" style="justify-content:space-between"><h2>Historial de sensores</h2><select id="variable" aria-label="Sensor del gráfico"><option value="peso_g">Peso total (g)</option><option value="distancia_cm">Distancia (cm)</option><option value="ldr">Luz (ADC)</option><option value="pir">Movimiento (0/1)</option></select></div><p class="muted">Últimas 12 muestras · Los datos ausentes no se interpolan.</p><svg id="grafico" class="chart" viewBox="0 0 500 215" role="img" aria-label="Historial de sensores"></svg><p id="resumenGrafico" class="muted"></p></section><section class="panel"><h2>Últimas entregas</h2><p class="muted">Peso estimado y orden de bloqueo. No verifica cierre físico.</p><div class="scroll"><table><thead><tr><th>Depósito</th><th>Paquete</th><th>Estado</th></tr></thead><tbody id="entregas"></tbody></table></div></section></div>
</section>
<section class="view" id="view-vision" hidden><div class="subhead"><h2>Cámara e inteligencia artificial</h2><p class="muted">Vista previa bajo demanda y última evidencia guardada por Python.</p></div><div class="twocol"><article class="panel"><h2>Cámara OV3660</h2><p class="muted">Abre la interfaz original de la ESP32-S3 para encuadrar y capturar el QR. No se inicia ninguna transmisión desde este panel.</p><div class="imagebox"><div style="text-align:center;padding:20px"><svg width="64" height="64" viewBox="0 0 64 64" fill="none" stroke="#45d2e7" stroke-width="2"><rect x="8" y="15" width="48" height="34" rx="7"/><circle cx="32" cy="32" r="11"/><path d="M22 15l4-6h12l4 6"/></svg><p>ESP32-S3 · 320 × 240</p></div></div><div class="actions"><a class="btn primary hidden" id="camaraLink" target="_blank" rel="noopener noreferrer">Abrir cámara y capturar QR</a><span id="camaraNota" class="muted"></span></div><p class="smallnote">Pausa la vista previa al terminar. Evita abrir varias pestañas de la cámara.</p></article><article class="panel"><h2>Última evidencia IA local</h2><p class="muted">No es una captura en vivo ni está vinculada a una fila del historial.</p><div class="actions"><select id="tipoFoto" aria-label="Tipo de evidencia"><option value="resultado">Resultado de YOLO</option><option value="original">Fotografía original</option></select><button id="cargarFoto">Cargar / actualizar foto</button></div><div class="imagebox"><img id="fotoIA" hidden alt="Última fotografía local de IA"><span id="fotoVacia" class="muted">Pulsa Cargar para consultar la evidencia.</span></div><p id="fechaFoto" class="smallnote" role="status"></p></article></div></section>
<section class="view" id="view-pases" hidden><div class="subhead"><h2>Generar pase QR</h2><p class="muted">Autorizaciones temporales de un solo uso, registradas en la misma base SQLite del servidor.</p></div><div class="twocol"><article class="panel"><h2>Nuevo pase</h2><p>Vigencia: 30 minutos. El pase no abre el seguro por sí solo; debe ser leído y validado por el servidor.</p><div class="actions"><button class="primary" id="generar">Generar QR de un uso</button></div><p class="smallnote">Cada generación crea un pase diferente. Los anteriores no se revocan automáticamente. No compartas el QR fuera de la demostración.</p><p id="qrMensaje" role="status" class="smallnote"></p></article><article class="panel"><h2>QR generado</h2><div class="imagebox qrbox"><img id="imagenQR" hidden alt="Pase QR temporal"><span id="qrVacio" class="muted">No hay pase generado en esta página.</span></div><div class="actions"><a id="descargarQR" class="btn hidden" download="pase_safedrop.png">Descargar PNG</a><span id="venceQR" class="muted"></span></div><p class="smallnote">La fecha indica caducidad, no confirma si el pase ya fue utilizado.</p></article></div></section>
<section class="view" id="view-historial" hidden><div class="subhead"><h2>Historial y exportación</h2><p class="muted">Últimos 20 registros por colección de eventos y 12 muestras de sensores; no es el historial completo de Firestore.</p></div><article class="panel"><div class="filters"><label class="field">Colección<select id="coleccion"><option value="entregas">Entregas</option><option value="autorizaciones">Autorizaciones QR</option><option value="eventos_ia">Detecciones IA</option><option value="sensores">Sensores</option></select></label><label class="field">Fecha local<input id="filtroFecha" type="date"></label><label class="field">Resultado<select id="filtroEstado"></select></label><button id="limpiar">Limpiar filtros</button><button id="exportar" class="primary">Exportar CSV</button></div><p class="muted" id="filtroInfo"></p><div class="scroll"><table><thead id="histHead"></thead><tbody id="histRows"></tbody></table></div></article></section>
<div class="foot">Consulta local · Estados cada 30 s, sensores cada 120 s y demás historiales cada 5 min, con caché. El seguro indica la última orden, no una posición medida. Las fotografías de IA se guardan en la computadora. Los pases se registran en SQLite, no en Firestore.</div></main>
<script>
'use strict';
const $=id=>document.getElementById(id);let data=null,busy=false;
function el(tag,txt,cl){const x=document.createElement(tag);if(txt!==undefined)x.textContent=txt;if(cl)x.className=cl;return x;}
function fmt(v,s='',dec=1){return typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('es-MX',{maximumFractionDigits:dec})+s:'Sin dato';}
function date(v){const d=new Date(v||'');return Number.isNaN(+d)?'—':d.toLocaleString('es-MX',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});}
function age(v){const t=Date.parse(v||'');return Number.isFinite(t)?Math.max(0,(Date.now()-t)/1000):Infinity;}
function card(parent,label,value,detail,cls){const a=el('article',undefined,'card');a.append(el('div',label,'label'),el('div',value,'value '+(cls||'')),el('div',detail,'status'));parent.append(a);}
function state(x,labels){return labels[String(x)]||['Sin dato','warn'];}
function sensorCards(s){const p=$('sensores');p.replaceChildren();const old=age(s?.fecha)>120;const entries=[['PIR · movimiento',s?.pir===1?'Movimiento':s?.pir===0?'Sin movimiento':'Sin dato','pir'],['LDR · iluminación',fmt(s?.ldr,' ADC',0),'ldr'],['HC-SR04 · distancia',fmt(s?.distancia_cm,' cm',2),'distancia_cm'],['HX711 · peso total',fmt(s?.peso_g,' g',2),'peso_g']];for(const [label,value,k] of entries){const v=s?.[k];const a=s?.edad_lecturas_s?.[k];card(p,label,value,v==null?'Lectura ausente o vencida':old?'Última lectura · antigua':typeof a==='number'?'Antigüedad al registrar: '+fmt(a,' s'):'Última lectura registrada',v==null||old?'warn':'');}$('fechaSensores').textContent='Última muestra: '+date(s?.fecha)+(old?' · sin datos recientes':'');}
function deviceCards(d){const p=$('dispositivos');p.replaceChildren();const old=age(d?.fecha)>120;const entries=[['MQTT (monitor)',state(d?.mqtt_conectado,{'true':['Conectado','good'],'false':['Desconectado','bad']})],['Cámara',state(d?.camara,{'CONECTADA':['Conectada','good'],'DESCONECTADA':['Desconectada','bad']})],['Iluminación (relé)',state(d?.rele,{'1':['Encendida','good'],'0':['Apagada','']})],['Seguro (orden)',state(d?.seguro_ordenado,{'ABIERTA':['Desbloqueado','warn'],'CERRADA':['Bloqueo ordenado','good'],'SIN_CALIBRAR':['Sin calibrar','warn']})]];for(const [label,[value,cls]] of entries)card(p,label,value,old?'Reporte antiguo o ausente':'Último estado publicado',old?'warn':cls);$('fechaDispositivos').textContent='Último reporte: '+date(d?.fecha)+(old?' · no confirma conexión actual':'');}
const etiquetas={DEPOSITO_DETECTADO:['Depósito','warn'],BLOQUEO_ORDENADO:['Bloqueo ordenado','good'],PERSONA_DETECTADA:['Persona','good'],SIN_PERSONA:['Sin persona',''],ERROR_IA:['Error IA','bad'],AUTORIZADO:['Autorizado','good'],RECHAZADO:['Rechazado','bad'],SIN_QR:['Sin QR','warn']};
function status(v){const [s,c]=(Object.hasOwn(etiquetas,v)?etiquetas[v]:null)||['Desconocido','warn'];return el('span',s,'pill '+c);}
function tabla(id,rows,cols,render){const b=$(id);b.replaceChildren();if(!Array.isArray(rows)||!rows.length){const t=el('tr'),c=el('td','Sin registros disponibles','muted');c.colSpan=cols;t.append(c);b.append(t);return;}for(const r of rows){const t=el('tr');for(const v of render(r)){const c=el('td');if(v instanceof Node)c.append(v);else c.textContent=v;t.append(c);}b.append(t);}}
function graph(){const svg=$('grafico'),ns='http://www.w3.org/2000/svg';svg.replaceChildren();const k=$('variable').value,rows=[...(data?.sensores?.datos||[])].reverse();const points=rows.map(r=>({v:r[k],t:r.fecha_pc}));const valid=points.filter(p=>typeof p.v==='number'&&Number.isFinite(p.v));function shape(tag,attrs,txt){const n=document.createElementNS(ns,tag);for(const [a,v] of Object.entries(attrs))n.setAttribute(a,v);if(txt!==undefined)n.textContent=txt;svg.append(n);return n;}if(!valid.length){shape('text',{x:250,y:110,'text-anchor':'middle'},'Sin muestras válidas');$('resumenGrafico').textContent='';return;}let lo=Math.min(...valid.map(p=>p.v)),hi=Math.max(...valid.map(p=>p.v));if(lo===hi){lo-=.5;hi+=.5;}const X=i=>55+i*425/Math.max(1,points.length-1),Y=v=>174-(v-lo)/(hi-lo)*150;for(let i=0;i<4;i++){const v=lo+(hi-lo)*i/3,y=Y(v);shape('line',{x1:55,x2:480,y1:y,y2:y,stroke:'#293a4f'});shape('text',{x:48,y:y+4,'text-anchor':'end'},fmt(v,'',1));}let prev=null;points.forEach((p,i)=>{if(typeof p.v!=='number'||!Number.isFinite(p.v)){prev=null;return;}const x=X(i),y=Y(p.v);if(prev)shape('line',{x1:prev.x,y1:prev.y,x2:x,y2:y,stroke:'#39c4df','stroke-width':2});const c=shape('circle',{cx:x,cy:y,r:3,fill:'#39c4df'});const title=document.createElementNS(ns,'title');title.textContent=date(p.t)+' · '+fmt(p.v,'',2);c.append(title);prev={x,y};});shape('text',{x:55,y:198},date(points[0].t));if(points.length>1)shape('text',{x:480,y:198,'text-anchor':'end'},date(points.at(-1).t));$('resumenGrafico').textContent=valid.length+' muestras válidas de '+points.length+' mostradas.';}
function render(){const s=data?.estado?.datos;sensorCards(s?.sensores);deviceCards(s?.dispositivos);tabla('entregas',data?.entregas?.datos,3,r=>[date(r.fecha_pc),fmt(r.peso_paquete_estimado_g,' g',2),status(r.estado)]);graph();summary();historial();const errores=Object.entries(data||{}).filter(([k,v])=>v?.error).map(([k])=>k);$('aviso').classList.toggle('hidden',!errores.length);$('aviso').textContent=errores.length?'No se pudo actualizar: '+errores.join(', ')+'. Se muestran los últimos datos disponibles, si existen.':'';$('conexion').textContent=errores.length?'Firestore · actualización parcial':'Firestore · consulta disponible';$('conexion').className=errores.length?'warn':'good';$('ultima').textContent='Consulta de estado: '+date(data?.estado?.consulta);}
function summary(){const p=$('resumen');p.replaceChildren();const metrics=[['Entregas registradas','entregas',()=>true],['QR autorizados','autorizaciones',r=>r.estado==='AUTORIZADO'],['Eventos con persona','eventos_ia',r=>r.estado==='PERSONA_DETECTADA'],['Errores IA','eventos_ia',r=>r.estado==='ERROR_IA']];for(const [label,k,pred] of metrics){const rows=data?.[k]?.datos;card(p,label,Array.isArray(rows)?String(rows.filter(pred).length):'—',Array.isArray(rows)?'De '+rows.length+' registros recientes'+(data[k].error?' · caché':''):'Sin datos',data?.[k]?.error?'warn':'');}}
const campos={sensores:[['Fecha','fecha_pc'],['PIR','pir'],['Luz (ADC)','ldr'],['Distancia (cm)','distancia_cm'],['Peso (g)','peso_g'],['Lecturas completas','lecturas_completas']],entregas:[['Fecha','fecha_pc'],['Estado','estado'],['Peso paquete (g)','peso_paquete_estimado_g'],['Peso base (g)','peso_base_g'],['Peso total (g)','peso_total_g'],['Fecha bloqueo','fecha_bloqueo_pc'],['Fuente','fuente_peso']],autorizaciones:[['Fecha','fecha_pc'],['Estado','estado']],eventos_ia:[['Fecha','fecha_pc'],['Estado','estado'],['Personas','personas'],['Conf. máxima (%)','conf'],['Inferencia (s)','tiempo_ia_s'],['Motivo','motivo']]};
function campo(r,k){if(k==='conf')return Array.isArray(r.confianzas_pct)&&r.confianzas_pct.length?Math.max(...r.confianzas_pct):null;return r[k]??null;}
function localDay(v){const d=new Date(v||'');if(Number.isNaN(+d))return '';return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');}
function filas(){const k=$('coleccion').value,rows=data?.[k]?.datos||[];return rows.filter(r=>(!$('filtroFecha').value||localDay(r.fecha_pc)===$('filtroFecha').value)&&(!$('filtroEstado').value||r.estado===$('filtroEstado').value));}
function opciones(){const k=$('coleccion').value,estados={sensores:[],entregas:['DEPOSITO_DETECTADO','BLOQUEO_ORDENADO'],autorizaciones:['AUTORIZADO','RECHAZADO','SIN_QR'],eventos_ia:['PERSONA_DETECTADA','SIN_PERSONA','ERROR_IA']};$('filtroEstado').replaceChildren(new Option('Todos',''),...estados[k].map(v=>new Option(etiquetas[v][0],v)));$('filtroEstado').disabled=k==='sensores';}
function historial(){const k=$('coleccion').value,cols=campos[k],rows=filas(),tr=el('tr');for(const [label] of cols)tr.append(el('th',label));$('histHead').replaceChildren(tr);tabla('histRows',rows,cols.length,r=>cols.map(([_,key])=>key==='estado'?status(r.estado):key.startsWith('fecha')?date(campo(r,key)):campo(r,key)??'—'));$('filtroInfo').textContent=rows.length+' de '+(data?.[k]?.datos?.length??0)+' registros recientes · '+(data?.[k]?.error?'datos en caché':'consulta: '+date(data?.[k]?.consulta));$('exportar').disabled=!rows.length;}
let blobQR=null,blobFoto=null,venceActual=null;
function revisarVigencia(){if(venceActual&&Date.now()>=Date.parse(venceActual)){$('venceQR').textContent='Caducado: '+date(venceActual);$('descargarQR').classList.add('hidden');$('imagenQR').hidden=true;$('qrVacio').hidden=false;$('qrVacio').textContent='Pase caducado. Genera uno nuevo.';if(blobQR){URL.revokeObjectURL(blobQR);blobQR=null;}}}
setInterval(revisarVigencia,1000);
function descargarBlob(blob,nombre){const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download=nombre;a.click();setTimeout(()=>URL.revokeObjectURL(u),30000);}
function csvCell(v){let t=String(v??'');if(typeof v==='string'&&/^[\s]*[=+@\-]|^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replaceAll('"','""')+'"';}
$('exportar').onclick=()=>{const k=$('coleccion').value,cols=campos[k],rows=filas();const csv=[cols.map(c=>csvCell(c[0])).join(','),...rows.map(r=>cols.map(c=>csvCell(campo(r,c[1]))).join(','))].join('\r\n');descargarBlob(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}),'safedrop_'+k+'.csv');};
$('coleccion').onchange=()=>{opciones();historial();};$('filtroFecha').onchange=historial;$('filtroEstado').onchange=historial;$('limpiar').onclick=()=>{$('filtroFecha').value='';$('filtroEstado').value='';historial();};opciones();historial();
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{for(const n of document.querySelectorAll('[data-view]'))n.classList.toggle('active',n===b);for(const v of document.querySelectorAll('.view'))v.hidden=v.id!=='view-'+b.dataset.view;};
fetch('/api/config').then(r=>r.json()).then(c=>{if(c.camara){$('camaraLink').href=c.camara;$('camaraLink').classList.remove('hidden');}else $('camaraNota').textContent='Configura SAFEDROP_CAMARA_IP antes de iniciar.';}).catch(()=>{$('camaraNota').textContent='Configuración no disponible.';});
$('cargarFoto').onclick=async()=>{const b=$('cargarFoto');b.disabled=true;$('tipoFoto').disabled=true;try{const r=await fetch('/api/evidencia/'+$('tipoFoto').value,{cache:'no-store'});if(!r.ok)throw Error('No hay una imagen local válida.');const fecha=r.headers.get('X-Fecha-Imagen');const u=URL.createObjectURL(await r.blob());if(blobFoto)URL.revokeObjectURL(blobFoto);blobFoto=u;$('fotoIA').src=u;$('fotoIA').hidden=false;$('fotoVacia').hidden=true;$('fechaFoto').textContent='Archivo actualizado: '+date(fecha)+' · '+$('tipoFoto').selectedOptions[0].textContent;}catch(e){$('fotoIA').hidden=true;$('fotoVacia').hidden=false;$('fechaFoto').textContent='No hay evidencia disponible; espera una captura IA válida.';}finally{b.disabled=false;$('tipoFoto').disabled=false;}};
$('generar').onclick=async()=>{if(!confirm('¿Crear un nuevo pase de acceso de 30 minutos y un solo uso?'))return;const b=$('generar');b.disabled=true;$('qrMensaje').textContent='Generando pase…';try{const r=await fetch('/api/pase',{method:'POST',headers:{'X-SafeDrop-Token':'__TOKEN__','Content-Type':'application/json'},body:'{}'});if(!r.ok)throw Error((await r.json()).error||'No se pudo crear el pase.');const vence=r.headers.get('X-Vence');const u=URL.createObjectURL(await r.blob());if(blobQR)URL.revokeObjectURL(blobQR);blobQR=u;$('imagenQR').src=u;$('imagenQR').hidden=false;$('qrVacio').hidden=true;$('descargarQR').href=u;$('descargarQR').classList.remove('hidden');venceActual=vence;$('venceQR').textContent='Vence: '+date(vence);revisarVigencia();$('qrMensaje').textContent='Pase creado en SQLite. Mantén el QR privado.';}catch(e){$('qrMensaje').textContent=e.message+' El pase anterior, si existe, no cambia.';}finally{b.disabled=false;}};
async function refresh(){if(busy)return;busy=true;$('actualizar').disabled=true;try{const r=await fetch('/api/datos',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);data=await r.json();render();}catch(e){for(const n of document.querySelectorAll('#dispositivos .value,#sensores .value')){n.classList.remove('good','bad');n.classList.add('warn');}$('conexion').textContent='Panel sin conexión';$('conexion').className='bad';$('aviso').classList.remove('hidden');$('aviso').textContent='No se pudo consultar el servidor local. Los datos visibles pueden estar desactualizados.';}finally{busy=false;$('actualizar').disabled=false;}}
$('actualizar').addEventListener('click',refresh);$('variable').addEventListener('change',graph);sensorCards(null);deviceCards(null);refresh();setInterval(()=>{if(!document.hidden)refresh();},15000);
</script></body></html>'''


def crear_handler(consulta, emitir=generar_pase):
    token = secrets.token_urlsafe(32)
    ultimo_pase = -float('inf')
    class Handler(BaseHTTPRequestHandler):
        def host_valido(self):
            return self.headers.get('Host') in (f'{HOST}:{PORT}', f'localhost:{PORT}')

        def respuesta(self, cuerpo, tipo, codigo=200, extras=None):
            self.send_response(codigo)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(cuerpo)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            for k, v in (extras or {}).items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(cuerpo)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def json(self, datos, codigo=200):
            self.respuesta(json.dumps(datos, ensure_ascii=False, allow_nan=False).encode('utf-8'), 'application/json; charset=utf-8', codigo)

        def do_GET(self):
            if not self.host_valido():
                self.send_error(403)
                return
            if self.path == '/':
                self.respuesta(HTML.replace('__TOKEN__', token).encode('utf-8'), 'text/html; charset=utf-8')
            elif self.path == '/api/salud':
                self.json({'servicio': 'safedrop-dashboard-v2', 'estado': 'activo'})
            elif self.path == '/api/datos':
                self.json(consulta.datos())
            elif self.path == '/api/config':
                self.json({'camara': camara_url()})
            elif self.path in ('/api/evidencia/original', '/api/evidencia/resultado'):
                foto = evidencia(self.path.rsplit('/', 1)[-1])
                if foto is None:
                    self.json({'error': 'Imagen no disponible'}, 404)
                else:
                    self.respuesta(foto[0], 'image/jpeg', extras={'X-Fecha-Imagen': foto[1]})
            else:
                self.send_error(404)

        def do_POST(self):
            nonlocal ultimo_pase
            if not self.host_valido() or self.headers.get('Origin') not in ORIGENES or not secrets.compare_digest(self.headers.get('X-SafeDrop-Token', ''), token):
                self.json({'error': 'Solicitud no autorizada'}, 403)
                return
            if self.path != '/api/pase':
                self.send_error(404)
                return
            if self.headers.get('Content-Type') != 'application/json' or self.headers.get('Content-Length') != '2' or self.headers.get('Transfer-Encoding'):
                self.json({'error': 'Solicitud invalida'}, 400)
                return
            self.connection.settimeout(5)
            try:
                cuerpo = self.rfile.read(2)
            except OSError:
                return
            if cuerpo != b'{}':
                self.json({'error': 'Solicitud invalida'}, 400)
                return
            ahora = time.monotonic()
            if ahora - ultimo_pase < 3:
                self.json({'error': 'Espera unos segundos antes de generar otro pase'}, 429)
                return
            ultimo_pase = ahora
            try:
                imagen, vence = emitir()
            except Exception as exc:
                print('Error al crear pase:', type(exc).__name__, flush=True)
                self.json({'error': 'No se pudo completar la generación. Revisa las dependencias y SQLite; un pase pudo quedar registrado.'}, 500)
                return
            self.respuesta(imagen, 'image/png', extras={'X-Vence': vence})
    return Handler


def main():
    import firebase_admin
    from firebase_admin import firestore
    app = firebase_admin.initialize_app()
    if app.project_id != PROYECTO:
        raise SystemExit('Credenciales de otro proyecto. No se consultaran datos.')
    consulta = Consulta(firestore.client())
    with HTTPServer((HOST, PORT), crear_handler(consulta)) as servidor:
        print('=== SAFEDROP - DASHBOARD V2 ===', flush=True)
        print('Proyecto:', app.project_id, flush=True)
        print(f'Abre http://{HOST}:{PORT}/ en tu navegador.', flush=True)
        print('Firestore solo lectura. Pases QR locales. Ctrl+C para detener.', flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            print('\nDashboard detenido.', flush=True)


if __name__ == '__main__':
    main()
