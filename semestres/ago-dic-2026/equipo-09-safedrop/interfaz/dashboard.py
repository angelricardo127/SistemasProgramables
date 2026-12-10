# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Presentar la interfaz de monitoreo integrada.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA
# Archivo: dashboard.py
# Objetivo: Panel automatico y galeria de visitas en Firestore.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
"""Panel local de monitoreo y emision de pases."""
import argparse
import importlib.util
import io
import os
import secrets
import subprocess
import time
import sys
from datetime import datetime, timezone
from functools import lru_cache
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'servidor'))
# Cargar la implementacion real, no el lanzador homonimo de servidor/.
_ruta_v2 = Path(__file__).resolve().with_name('dashboard_base.py')
_spec_v2 = importlib.util.spec_from_file_location('_safedrop_dashboard_v2_impl', _ruta_v2)
if _spec_v2 is None or _spec_v2.loader is None:
    raise ImportError(f'No se pudo cargar el dashboard V2 desde {_ruta_v2}')
v2 = importlib.util.module_from_spec(_spec_v2)
_spec_v2.loader.exec_module(v2)
from evidencias_firebase import conectar, VISITAS, FOTOS, FOTO_ID, MAX_JPG, coincide
from qr_ensayo import crear_pase_ensayo
from qr_validacion import crear_pase_v42
from autorizacion_qr import crear_pase_v50
from vista_qr import consultar as consultar_vista
from actividad import resumen_actividad

HOST, PORT = '127.0.0.1', 8083
HTML = r'''<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SafeDrop IA | Centro de monitoreo __REVISION__</title>
<style>
:root{color-scheme:dark;--bg:#0d1522;--panel:#142233;--line:#2b4056;--text:#e9f4fd;--muted:#a7bdce;--cyan:#63d7eb;--green:#61e2ad;--amber:#ffc86e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px system-ui,sans-serif}
header{border-bottom:1px solid var(--line);padding:22px max(20px,5vw);display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.logo{background:#174151;color:var(--cyan);padding:12px;border-radius:12px;font-weight:800}
h1,h2,h3,p{margin:0 0 10px}h1{font-size:24px;margin:0}h2{font-size:20px}h3{font-size:15px}
small,.muted{color:var(--muted)}.status{margin-left:auto;color:var(--muted)}main{max-width:1250px;margin:28px auto;padding:0 20px}
nav{display:flex;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:22px}nav a{padding:10px 13px;text-decoration:none;border-radius:8px;border:1px solid transparent}nav a[aria-current=page]{background:#174151;border-color:#3e93aa;color:#d9faff}nav a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--cyan);outline-offset:3px}.filtros{display:flex;gap:12px;flex-wrap:wrap;align-items:end;margin:16px 0}.filtros label{display:grid;gap:5px;flex:1 1 150px;color:var(--muted);font-size:13px}.filtros input,.filtros select{min-width:0;width:100%;background:#0b1420;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:10px;font:inherit}.indicadores .tile strong{color:var(--cyan)}.fotos figcaption{line-height:1.5}.tile strong{overflow-wrap:anywhere}.actividad-acciones{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:14px 0}.secundario{background:#253b4c;border-color:var(--line)}
a{color:var(--cyan)}.panel,.tile{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0}
.tile strong{display:block;font-size:24px;margin:8px 0}.row{display:grid;grid-template-columns:1fr 1fr;gap:16px}
section{margin:22px 0;scroll-margin-top:12px}.notice{border:1px solid #826536;background:#30271c;border-radius:10px;padding:12px;color:var(--amber);margin-bottom:18px}
.fotos{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px;margin-top:12px}
figure{margin:0;min-width:0;background:#0b1420;border-radius:9px;overflow:hidden}
figure img{width:100%;aspect-ratio:4/3;object-fit:contain;display:block}figcaption{padding:10px;font-size:13px;overflow-wrap:anywhere}
article.visita{margin:12px 0}.tag{color:var(--cyan)}.placeholder{padding:20px;color:var(--muted)}
table{width:100%;border-collapse:collapse}td,th{padding:10px;text-align:left;border-bottom:1px solid var(--line);font-size:13px}
.scroll{overflow:auto}button{background:#17607b;color:white;border:1px solid #3e93aa;padding:12px 16px;border-radius:8px;cursor:pointer;font-weight:600}button:disabled{opacity:.5}
figure a{display:inline-block;margin:0 10px 10px;font-size:13px}figure img{cursor:zoom-in}.pruebas{display:flex;gap:12px;flex-wrap:wrap}[hidden]{display:none!important}#qrimg{max-width:240px;width:100%;background:white;margin:12px 0}svg{width:100%;height:auto}
.vista-marco{position:relative;width:min(100%,560px);aspect-ratio:4/3;background:#080e17;border:1px solid var(--cyan);border-radius:12px;overflow:hidden;margin:16px auto}.vista-marco img{width:100%;height:100%;object-fit:contain;display:block}.vista-guia{position:absolute;left:22%;right:22%;top:13%;bottom:13%;border:2px dashed #61e2ad;pointer-events:none;border-radius:8px}.vista-centro{position:absolute;left:50%;top:50%;color:#61e2ad;transform:translate(-50%,-50%);font-size:25px;pointer-events:none}@media(max-width:740px){.row{grid-template-columns:1fr}.status{margin-left:0}}
</style></head><body><header><div class="logo">SD</div><div><h1>SafeDrop IA</h1><small>Equipo 09 · Centro de monitoreo __REVISION__</small></div><span class="status" id="estado">Consultando Firestore...</span></header>
<main><nav aria-label="Secciones del panel"><a href="#inicio">Inicio</a><a href="#visitas">Visitas y evidencias</a><a href="#actividad">Actividad</a><a href="#pases">Pases QR</a><a id="navVista" href="#vistaqr" hidden>Cámara QR</a><a href="#diagnostico">Diagnóstico</a></nav>
<div class="notice">__AVISO_MODO__ Los estados del seguro son órdenes registradas; no prueban la posición real del servo. Solo capturas consentidas.</div>
<section id="inicio"><h2>Resumen de actividad reciente</h2><p class="muted" id="indicadoresNota">Esperando registros de Firestore.</p><div class="grid indicadores" id="indicadores" aria-label="Indicadores recientes"></div><h2>Estado del sistema</h2><p class="muted" id="fecha">Sin datos todavía</p><div class="grid" id="tarjetas"></div>
<div class="row"><div class="panel"><h3>Historial de peso (g)</h3><svg id="grafico" viewBox="0 0 400 150" role="img" aria-label="Historial de peso"></svg><small id="graficoNota">Esperando muestras.</small></div>
<div class="panel"><h3>Depósitos registrados recientemente</h3><div class="scroll"><table><thead><tr><th>Fecha</th><th>Peso estimado</th><th>Estado</th></tr></thead><tbody id="entregas"></tbody></table></div></div></div></section>
<section id="visitas"><h2>Visitas y evidencias fotográficas</h2><p class="muted" id="visitasNota">Actualización automática · últimas diez visitas.</p><div id="lista"></div></section>
<section id="actividad" class="panel"><h2>Actividad unificada</h2><p class="muted" id="actividadNota">Últimas diez visitas y diez depósitos registrados. Un vínculo expresa coincidencia durante la visita, no confirma identidad ni cierre físico.</p><div class="filtros"><label>Desde (fecha local)<input type="date" id="desde"></label><label>Hasta (fecha local)<input type="date" id="hasta"></label><label>Tipo de evento<select id="tipoEvento"><option value="">Todos</option><option>Visita</option><option>QR</option><option>Depósito reportado</option><option>Orden de bloqueo</option><option>Cancelación de bloqueo</option><option>Solicitud de seguro</option></select></label><label>Resultado / estado<select id="resultadoEvento"><option value="">Todos</option></select></label></div><div class="actividad-acciones"><button id="limpiarFiltros" class="secundario" type="button">Limpiar filtros</button><button id="exportarActividad" type="button" disabled>Descargar CSV</button><small id="filtroNota" role="status">Sin datos todavía.</small></div><div class="scroll"><table><thead><tr><th>Fecha</th><th>Evento</th><th>QR / estado</th><th>Peso estimado</th><th>Visita</th></tr></thead><tbody id="actividadFilas"></tbody></table></div></section>
<section id="pases" class="panel"><h2>Pases QR · __MODO_PASE__</h2><p class="muted">Pases temporales de un solo uso en la base local correspondiente. __AVISO_PASES__</p>
<div id="emision" hidden><button id="generar">Generar QR temporal</button><div><img id="qrimg" alt="QR de ensayo" hidden></div><a id="guardar" download="qr_safedrop_validacion.png" hidden>Guardar QR</a></div><p id="qrNota" role="status">Consulta únicamente.</p></section>
<section id="vistaqr" class="panel" hidden><h2>Cámara QR · vista previa</h2><p class="muted">Encuadra el código completo dentro de la guía, de frente y sin reflejos. La guía es orientativa; el reconocimiento automático analiza toda la foto.</p><div class="vista-marco"><img id="vistaImg" alt="Vista previa de la cámara" hidden><div class="vista-guia"></div><div class="vista-centro">+</div></div><p id="vistaNota" role="status">Esperando una imagen reciente.</p><button id="vistaPausa">Pausar vista</button><small> La vista solo funciona en la PC del prototipo. No se guarda ni se sube esta vista previa. Durante una visita se muestran las capturas automáticas, sin solicitar otra foto.</small></section>
<section id="diagnostico" class="panel"><h2>Diagnóstico de componentes</h2><p class="muted">Pruebas de integración y lectura de sensores. No confirman por sí mismas el funcionamiento físico.</p><div class="grid" id="diagTarjetas"></div><div id="diagAcciones" hidden class="pruebas"><button id="probarBuzzer">Probar buzzer (1 s)</button></div><p id="diagNota" role="status">Solo consulta. Relé en modo normal; servo sin actuación desde el panel.</p><small>Para verificar el relé, observa su reporte al activar el PIR en oscuridad. No se envían órdenes al relé ni al servo desde este panel.</small></section>
<small>Actualización automática cada 20 s con la pestaña visible. Las fotos se consultan de Firestore. Panel local, sin acceso público.</small></main>
<script>
'use strict';
const $=id=>document.getElementById(id);
const nodo=(tipo,txt,clase)=>{const n=document.createElement(tipo);if(txt!==undefined)n.textContent=String(txt);if(clase)n.className=clase;return n;};
const fecha=x=>{const d=new Date(x||'');return Number.isFinite(+d)?d.toLocaleString('es-MX'):'—';};
const num=(x,u='')=>typeof x==='number'&&Number.isFinite(x)?x.toFixed(1)+u:'—';
let ocupado=false,ultimaLista=null,qrURL=null,vence=null;
const habilitado=__HABILITADO__;
const diagnostico=__DIAGNOSTICO__;
const vistaHabilitada=__VISTA_HABILITADA__;
function tarjetas(s,d){
 const valores=[['Movimiento',s.pir===1?'Detectado':s.pir===0?'Sin movimiento':'—'],['Luz',num(s.ldr,' ADC')],['Distancia',num(s.distancia_cm,' cm')],['Peso total',num(s.peso_g,' g')],['Cámara',d.camara||'—'],['Seguro · última orden',d.seguro_ordenado||'—']];
 $('tarjetas').replaceChildren(...valores.map(([k,v])=>{const t=nodo('div',undefined,'tile');t.append(nodo('small',k),nodo('strong',v));return t;}));
}
function grafico(filas){
 const svg=$('grafico');svg.replaceChildren();const datos=[...filas].reverse().map(r=>r.peso_g),v=datos.filter(x=>typeof x==='number'&&Number.isFinite(x));
 if(!v.length){$('graficoNota').textContent='No hay muestras válidas.';return;}
 let min=Math.min(...v),max=Math.max(...v);if(min===max){min-=1;max+=1;}
 const ns='http://www.w3.org/2000/svg',X=i=>48+i*335/Math.max(1,datos.length-1),Y=n=>125-(n-min)*105/(max-min);
 const forma=(t,a,txt)=>{const e=document.createElementNS(ns,t);for(const [k,x] of Object.entries(a))e.setAttribute(k,x);if(txt!==undefined)e.textContent=txt;svg.append(e);};
 forma('text',{x:3,y:20,fill:'#a7bdce','font-size':11},max.toFixed(1));forma('text',{x:3,y:125,fill:'#a7bdce','font-size':11},min.toFixed(1));let prev=null;
 datos.forEach((n,i)=>{if(typeof n!=='number'||!Number.isFinite(n)){prev=null;return;}const x=X(i),y=Y(n);if(prev)forma('line',{x1:prev[0],y1:prev[1],x2:x,y2:y,stroke:'#63d7eb','stroke-width':2});forma('circle',{cx:x,cy:y,r:3,fill:'#63d7eb'});prev=[x,y];});
 $('graficoNota').textContent=v.length+' muestras válidas de las últimas '+datos.length+'.';
}
function visitas(filas, entregas){
 const ids=new Set(filas.map(v=>v.id));
 entregas=entregas.filter(e=>ids.has(e.visita_id)&&['COINCIDENCIA_EN_VISITA_ACTIVA','VINCULO_CONTROLADOR_V5'].includes(e.asociacion_visita));
 const clave=JSON.stringify([filas,entregas]);if(clave===ultimaLista)return;
 ultimaLista=clave;$('lista').replaceChildren();
 if(!filas.length){$('lista').append(nodo('p','Todavía no hay visitas sincronizadas.','muted'));return;}
 for(const v of filas){
  const a=nodo('article',undefined,'panel visita');a.append(nodo('h3','Visita '+v.id),nodo('p',fecha(v.inicio)+' · '+v.estado+' · '+(v.cantidad_imagenes||0)+' imágenes','muted'));
  if(v.qr_autorizado_ensayo)a.append(nodo('p','QR autorizado en ensayo · sin apertura','tag'));
  if(v.qr_autorizado_v42)a.append(nodo('p','QR V4.2 autorizado y consumido · sin apertura','tag'));
  if(v.qr_autorizado_v50)a.append(nodo('p','QR autorizado y consumido · '+(v.actuacion||'Sin confirmación'),'tag'));
  for(const e of entregas.filter(e=>e.visita_id===v.id&&['COINCIDENCIA_EN_VISITA_ACTIVA','VINCULO_CONTROLADOR_V5'].includes(e.asociacion_visita)))a.append(nodo('p','Depósito asociado a la visita · '+num(e.peso_paquete_estimado_g,' g')+' · '+(e.estado||'—'),'tag'));
  const g=nodo('div',undefined,'fotos');
  for(const f of (v.fotos||[]).slice(0,5)){
   const fig=nodo('figure');if(f.foto_id&&!f.qr_detectado&&/^[0-9]{8}T[0-9]{6}_[0-9a-f]{6}_[0-9a-f]{10}_0[1-5]$/.test(f.foto_id)){
    const im=nodo('img');im.alt='Evidencia de visita';im.loading='lazy';im.src='/api/foto/'+f.foto_id;im.onerror=()=>{im.replaceWith(nodo('div','Imagen no disponible','placeholder'));ultimaLista=null;};const enlace=nodo('a');enlace.href=im.src;enlace.target='_blank';enlace.rel='noopener noreferrer';enlace.append(im);enlace.style.margin='0';enlace.style.display='block';const descarga=nodo('a','Descargar JPG');descarga.href=im.src;descarga.download=f.foto_id+'.jpg';fig.append(enlace,descarga);
   }else fig.append(nodo('div','Imagen no conservada','placeholder'));
   const conf=Array.isArray(f.confianzas_pct)&&f.confianzas_pct.length?Math.max(...f.confianzas_pct).toFixed(1)+'%':'—';
   fig.append(nodo('figcaption',fecha(f.hora)+' · '+f.personas+' persona(s) · Confianza '+conf+' · '+((f.resultado_qr_v50==='AUTORIZADO_V50'?'QR autorizado':f.resultado_qr_v50)||f.resultado_qr_v42||f.resultado_qr_ensayo|| (f.qr_detectado?'QR detectado':'Sin QR'))));g.append(fig);
  }
  a.append(g);$('lista').append(a);
 }
}
let datosActividad=[], actividadParcial=true, filasFiltradas=[];
const diaLocal=t=>{
 const d=new Date(t||'');
 return Number.isFinite(+d)?String(d.getFullYear()).padStart(4,'0')+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'):'';
};
function indicadores(a){
 const i=a.indicadores||{};
 const valores=[['Visitas recientes',i.visitas],['Visitas con QR autorizado',i.autorizadas],['Imágenes conservadas',i.imagenes],['Depósitos registrados',i.depositos]];
 $('indicadores').replaceChildren(...valores.map(([k,v])=>{const t=nodo('div',undefined,'tile');t.append(nodo('small',k),nodo('strong',Number.isInteger(v)?v:'—'));return t;}));
 $('indicadoresNota').textContent=(a.parcial?'Consulta parcial o sin conexión · ':'')+'Totales de las últimas diez visitas y diez depósitos disponibles; no son totales históricos.';
}
function actividad(a){
 datosActividad=Array.isArray(a.eventos)?a.eventos:[];
 actividadParcial=!!a.parcial;
 const sel=$('resultadoEvento'), anterior=sel.value;
 const estados=[...new Set(datosActividad.map(e=>e.estado).filter(Boolean))].sort();
 if(anterior&&!estados.includes(anterior))estados.unshift(anterior);
 sel.replaceChildren(new Option('Todos',''),...estados.map(s=>new Option(s,s)));
 sel.value=anterior;
 $('actividadNota').textContent=(actividadParcial?'Consulta parcial; los datos pueden ser anteriores. ':'')+'Últimas diez visitas y diez depósitos disponibles. Los vínculos provienen del contexto de visita o del controlador; no confirman identidad ni cierre físico.';
 renderActividad();
}
function renderActividad(){
 const desde=$('desde').value,hasta=$('hasta').value,tipo=$('tipoEvento').value,estado=$('resultadoEvento').value;
 const invalido=desde&&hasta&&desde>hasta;
 filasFiltradas=invalido?[]:datosActividad.filter(e=>{
  const dia=diaLocal(e.t);
  return (!tipo||e.tipo===tipo)&&(!estado||e.estado===estado)&&(!desde||(dia&&dia>=desde))&&(!hasta||(dia&&dia<=hasta));
 });
 const filas=filasFiltradas.map(e=>{const tr=nodo('tr');for(const x of [fecha(e.t),e.tipo,e.estado||'—',num(e.peso,' g'),e.id||'Sin vínculo'])tr.append(nodo('td',x));return tr;});
 if(!filas.length){const tr=nodo('tr'),td=nodo('td','No hay eventos que coincidan.');td.colSpan=5;tr.append(td);filas.push(tr);}
 $('actividadFilas').replaceChildren(...filas);
 $('filtroNota').textContent=invalido?'La fecha inicial debe ser anterior o igual a la final.':filasFiltradas.length+' de '+datosActividad.length+' eventos'+(actividadParcial?' · datos parciales/previos':'');
 $('exportarActividad').disabled=!filasFiltradas.length;
}
for(const id of ['desde','hasta','tipoEvento','resultadoEvento'])$(id).addEventListener('change',renderActividad);
$('limpiarFiltros').onclick=()=>{for(const id of ['desde','hasta','tipoEvento','resultadoEvento'])$(id).value='';renderActividad();};
function celdaCSV(valor){
 let s=valor==null?'':String(valor);
 // Impedir la interpretacion de texto como formula por hojas de calculo.
 if(typeof valor!=='number'&&(/^[\s\u0000-\u001f]*[=+\-@]/.test(s)||/^[\t\r\n]/.test(s)))s="'"+s;
 return '"'+s.replace(/"/g,'""')+'"';
}
$('exportarActividad').onclick=()=>{
 if(!filasFiltradas.length)return;
 const filas=[['Fecha local','Fecha UTC','Evento','Resultado o estado','Peso estimado (g)','Visita','Datos parciales o previos'],
 ...filasFiltradas.map(e=>[fecha(e.t),e.t,e.tipo,e.estado,e.peso,e.id,actividadParcial?'SI':'NO'])];
 const csv='\ufeff'+filas.map(f=>f.map(celdaCSV).join(',')).join('\r\n')+'\r\n';
 const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
 const a=nodo('a');a.href=url;a.download='safedrop_actividad_'+diaLocal(new Date().toISOString())+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
async function actualizar(){
 if(ocupado||document.hidden)return;ocupado=true;
 try{
  const r=await fetch('/api/resumen',{cache:'no-store'});if(!r.ok)throw Error('HTTP');
  const x=await r.json(),e=x.estado.datos||{},s=e.sensores||{},d=e.dispositivos||{};
  const edad=(Date.now()-Date.parse(s.fecha_pc||''))/1000;
  const vigentes=Number.isFinite(edad)&&edad>=-10&&edad<=90&&!x.estado.error;
  const edadD=(Date.now()-Date.parse(d.fecha||''))/1000;
  const vigD=Number.isFinite(edadD)&&edadD>=-10&&edadD<=90&&!x.estado.error;
  tarjetas(vigentes?s:{},vigD?d:{});
  const diag=[['PIR',vigentes&&(s.pir===0||s.pir===1)?'Lectura reciente':'Sin lectura reciente'],['LDR',vigentes?num(s.ldr,' ADC'):'—'],['Ultrasónico',vigentes?num(s.distancia_cm,' cm'):'—'],['HX711',vigentes?num(s.peso_g,' g'):'—'],['Relé · reporte',vigD?(String(d.rele)==='1'?'Encendido':String(d.rele)==='0'?'Apagado':'—'):'Sin reporte reciente'],['Cámara',vigD?(d.camara||'—'):'Sin reporte reciente']];
  $('diagTarjetas').replaceChildren(...diag.map(([k,v])=>{const t=nodo('div',undefined,'tile');t.append(nodo('small',k),nodo('strong',v));return t;}));
  $('fecha').textContent='Sensores: '+fecha(s.fecha_pc)+' · '+(vigentes?'reporte reciente':'sin reporte reciente')+' | Dispositivos: '+fecha(d.fecha)+' · '+(vigD?'reporte reciente':'sin reporte reciente');
  grafico(x.sensores.datos||[]);$('entregas').replaceChildren(...(x.entregas.datos||[]).slice(0,10).map(r=>{const tr=nodo('tr');for(const z of [fecha(r.fecha_pc),num(r.peso_paquete_estimado_g,' g'),r.estado||'—'])tr.append(nodo('td',z));return tr;}));
  const vv=x.visitas.datos||[], ee=x.entregas.datos||[];
  visitas(vv,ee);indicadores(x.actividad);actividad(x.actividad);$('visitasNota').textContent=x.visitas.error||'Últimas diez visitas · consulta: '+fecha(x.visitas.consulta);
  $('estado').textContent=[x.estado,x.sensores,x.entregas,x.visitas].some(k=>k.error)?'Consulta parcial · datos previos':'Firestore · consulta disponible';
 }catch(e){$('estado').textContent='Sin conexión · datos anteriores';$('fecha').textContent='No se confirma la vigencia de los estados.';tarjetas({},{});$('diagTarjetas').replaceChildren(nodo('p','Sin conexión · lecturas no verificadas','muted'));actividadParcial=true;renderActividad();$('actividadNota').textContent='Sin conexión · datos anteriores, si existen.';$('indicadoresNota').textContent='Sin conexión · indicadores anteriores, si existen.';}
 finally{ocupado=false;}
}
if(diagnostico){
 $('diagAcciones').hidden=false;$('diagNota').textContent='Prueba supervisada: confirma auditivamente el pitido. No se mueve el seguro.';
 $('probarBuzzer').onclick=async()=>{if(!confirm('¿Hay una persona junto al prototipo para confirmar el pitido?'))return;const b=$('probarBuzzer');b.disabled=true;try{const r=await fetch('/api/diagnostico/buzzer',{method:'POST',headers:{'Content-Type':'application/json','X-SafeDrop-Diagnostico':'__DIAG_TOKEN__'},body:'{}'});const j=await r.json();$('diagNota').textContent=j.mensaje||j.error||'Respuesta desconocida';}catch(e){$('diagNota').textContent='No se confirmó la publicación.';}finally{b.disabled=false;}};
}
if(habilitado){
 $('emision').hidden=false;$('qrNota').textContent='__NOTA_EMISION__';
 $('generar').onclick=async()=>{const b=$('generar');b.disabled=true;try{
 const r=await fetch('/api/pase',{method:'POST',headers:{'Content-Type':'application/json','X-SafeDrop-Token':'__TOKEN__'},body:'{}'});if(!r.ok)throw Error('No se pudo emitir');
 if(qrURL)URL.revokeObjectURL(qrURL);qrURL=URL.createObjectURL(await r.blob());vence=r.headers.get('X-Vence');$('qrimg').src=qrURL;$('qrimg').hidden=false;$('guardar').href=qrURL;$('guardar').hidden=false;$('qrNota').textContent='Vence: '+fecha(vence)+' · __NOTA_VIGENCIA__.';
 }catch(e){$('qrNota').textContent=e.message;}finally{b.disabled=false;}};
}
setInterval(()=>{if(vence&&Date.now()>=Date.parse(vence)){if(qrURL)URL.revokeObjectURL(qrURL);qrURL=null;vence=null;$('qrimg').hidden=true;$('guardar').hidden=true;$('qrNota').textContent='Pase caducado.';}},1000);
if(vistaHabilitada){
 $('navVista').hidden=false;$('vistaqr').hidden=false;
 let visible=false,pausa=false,enCurso=false,urlVista=null,venceVista=0,controlVista=null;
 const limpiarVista=()=>{if(urlVista)URL.revokeObjectURL(urlVista);urlVista=null;venceVista=0;$('vistaImg').hidden=true;$('vistaImg').removeAttribute('src');};
 const activa=()=>visible&&!pausa&&!document.hidden;
 function suspender(){if(controlVista)controlVista.abort();limpiarVista();$('vistaNota').textContent=pausa?'Vista pausada.':'Vista en espera.';}
 async function refrescarVista(){
  if(!activa()||enCurso)return;
  enCurso=true;const c=new AbortController();controlVista=c;
  const limite=setTimeout(()=>c.abort(),5000);
  try{
   const r=await fetch('/api/vista-qr',{cache:'no-store',headers:{'X-SafeDrop-Vista':'__TOKEN_VISTA_WEB__'},signal:c.signal});
   if(!activa())return;
   if(r.status===204){limpiarVista();$('vistaNota').textContent='Esperando una nueva imagen de la cámara…';return;}
   if(!r.ok)throw Error('Vista no disponible');
   const edad=Number(r.headers.get('X-Vista-Edad')),modo=r.headers.get('X-Vista-Modo');
   if(!Number.isFinite(edad)||edad<0||edad>12)throw Error('Imagen anterior');
   const blob=await r.blob();if(!activa())return;
   const nueva=URL.createObjectURL(blob);if(urlVista)URL.revokeObjectURL(urlVista);urlVista=nueva;
   $('vistaImg').src=nueva;$('vistaImg').hidden=false;venceVista=Date.now()+(12-edad)*1000;
   $('vistaNota').textContent=(modo==='CAPTURA'?'Captura automática 320 × 240':'Guía de encuadre 96 × 72')+' · actualización por imágenes';
  }catch(e){if(activa()){$('vistaNota').textContent='Sin nueva imagen; reintentando…';if(Date.now()>=venceVista)limpiarVista();}}
  finally{clearTimeout(limite);controlVista=null;enCurso=false;}
 }
 const observador=new IntersectionObserver(e=>{visible=e[0].isIntersecting;if(activa())refrescarVista();else suspender();},{threshold:0});
 observador.observe($('vistaqr'));
 $('vistaPausa').onclick=()=>{pausa=!pausa;$('vistaPausa').textContent=pausa?'Reanudar vista':'Pausar vista';if(activa())refrescarVista();else suspender();};
 document.addEventListener('visibilitychange',()=>{if(activa())refrescarVista();else suspender();});
 setInterval(()=>{if(urlVista&&Date.now()>=venceVista){limpiarVista();$('vistaNota').textContent='Esperando imagen reciente…';}refrescarVista();},1500);
}
// Una seccion visible por vez; los enlaces existentes siguen funcionando.
const secciones=['inicio','visitas','actividad','pases','vistaqr','diagnostico'];
function navegar(){
 let destino=location.hash.slice(1);
 if(!secciones.includes(destino)||(destino==='vistaqr'&&!vistaHabilitada))destino='inicio';
 for(const id of secciones)$(id).hidden=id!==destino;
 for(const a of document.querySelectorAll('nav a')){
  if(a.getAttribute('href')==='#'+destino)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 }
 window.scrollTo(0,0);
}
window.addEventListener('hashchange',navegar);navegar();
renderActividad();actualizar();setInterval(actualizar,20000);document.addEventListener('visibilitychange',actualizar);
</script></body></html>'''

def emitir_ensayo():
    import qrcode
    codigo, vence = crear_pase_ensayo()
    imagen = io.BytesIO()
    qrcode.make(codigo).save(imagen, format='PNG')
    return imagen.getvalue(), datetime.fromtimestamp(vence, timezone.utc).isoformat()

def emitir_v42():
    import qrcode
    codigo, vence = crear_pase_v42()
    imagen = io.BytesIO()
    qrcode.make(codigo).save(imagen, format='PNG')
    return imagen.getvalue(), datetime.fromtimestamp(vence, timezone.utc).isoformat()


def emitir_v50():
    import qrcode
    codigo, vence = crear_pase_v50()
    imagen = io.BytesIO()
    qrcode.make(codigo).save(imagen, format='PNG')
    return imagen.getvalue(), datetime.fromtimestamp(vence, timezone.utc).isoformat()


def publicar_buzzer():
    # Proceso acotado: no bloquear HTTP indefinidamente ante un broker caido.
    # No aceptar topicos ni mensajes de la solicitud del navegador.
    codigo = ("from paho.mqtt import publish; "
              "publish.single('safedrop/buzzer/cmd', 'ON', qos=1, "
              "retain=False, hostname='127.0.0.1', port=1883)")
    subprocess.run([sys.executable, '-c', codigo], timeout=6, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def crear_handler(db, permitir_pases=False, permitir_diagnostico=False, modo_v42=False, token_vista='', modo_v50=False):
    token_web_vista = secrets.token_urlsafe(32)
    vista_habilitada = bool(token_vista and permitir_pases and (modo_v42 or modo_v50))
    token_diag = secrets.token_urlsafe(32)
    ultima_prueba = -float('inf')
    # Reutilizar la proteccion Host/Origin/token y las cabeceras de V2.
    v2.PORT = PORT
    v2.ORIGENES = {f'http://{HOST}:{PORT}', f'http://localhost:{PORT}'}
    v2.HTML = (HTML.replace('__HABILITADO__', 'true' if permitir_pases else 'false')
               .replace('__DIAGNOSTICO__', 'true' if permitir_diagnostico else 'false')
               .replace('__DIAG_TOKEN__', token_diag)
               .replace('__MODO_PASE__', 'Recepción automática' if modo_v50 else ('V4.2' if modo_v42 else 'Ensayo V4.1'))
               .replace('__REVISION__', '· Proyecto final' if modo_v50 else 'V4.5')
               .replace('__AVISO_MODO__', 'Recepción automática con pase QR válido; prueba supervisada, mantener manos alejadas.' if modo_v50 else 'Modo de validación: la detección QR no abre el seguro.')
               .replace('__AVISO_PASES__', 'Estos pases pueden ordenar una apertura durante el modo integrado supervisado.' if modo_v50 else 'No abren el seguro ni son pases de producción.')
               .replace('__NOTA_EMISION__', 'Genera un pase QR para apertura supervisada.' if modo_v50 else 'Genera un pase temporal para validar el flujo automático sin accionar el seguro.')
               .replace('__NOTA_VIGENCIA__', 'apertura supervisada' if modo_v50 else 'solo ensayo')
               .replace('__VISTA_HABILITADA__', 'true' if vista_habilitada else 'false')
               .replace('__TOKEN_VISTA_WEB__', token_web_vista))
    consulta = v2.Consulta(db)
    padre = v2.crear_handler(consulta, emitir=emitir_v50 if modo_v50 else (emitir_v42 if modo_v42 else emitir_ensayo))

    def consultar_visitas():
        return [v2.documento(s) for s in db.collection(VISITAS).order_by(
            'inicio', direction='DESCENDING').limit(10).stream(retry=None, timeout=8)]

    @lru_cache(maxsize=50)
    def foto(ident):
        snap = db.collection(FOTOS).document(ident).get(retry=None, timeout=8)
        datos = snap.to_dict().get('jpeg') if snap.exists else None
        if not isinstance(datos, bytes) or not 0 < len(datos) <= MAX_JPG:
            raise ValueError('Imagen no disponible')
        if not datos.startswith(b'\xff\xd8') or not datos.endswith(b'\xff\xd9'):
            raise ValueError('JPEG invalido')
        return datos

    class Handler(padre):
        def do_GET(self):
            if not self.host_valido():
                self.send_error(403)
                return
            if self.path == '/':
                return super().do_GET()
            if self.path == '/api/salud':
                return self.json({'servicio': 'safedrop-dashboard-v3-ensayo', 'version': '4.2', 'revision': '5.0' if modo_v50 else '4.5', 'modo_qr': 'V50' if modo_v50 else ('V42' if modo_v42 else 'ENSAYO'), 'pases': permitir_pases})
            if self.path == '/api/vista-qr':
                if (not vista_habilitada or not secrets.compare_digest(
                        self.headers.get('X-SafeDrop-Vista', ''), token_web_vista)):
                    return self.json({'error': 'Vista no autorizada'}, 403)
                try:
                    frame = consultar_vista(token_vista)
                except Exception:
                    return self.json({'error': 'Capturador no disponible'}, 503)
                if frame is None:
                    return self.respuesta(b'', 'image/jpeg', 204)
                datos, modo, edad = frame
                return self.respuesta(datos, 'image/jpeg', extras={
                    'X-Vista-Modo': modo, 'X-Vista-Edad': str(edad)})
            if self.path == '/api/resumen':
                datos = {
                    'estado': consulta.cargar('estado', 30, consulta.estado),
                    'sensores': consulta.cargar('sensores', 120, lambda: consulta.historial('sensores', 12)),
                    'entregas': consulta.cargar('entregas', 120, lambda: consulta.historial('entregas', 10)),
                    'visitas': consulta.cargar('visitas', 20, consultar_visitas)}
                datos['actividad'] = resumen_actividad(datos['visitas'], datos['entregas'])
                return self.json(datos)
            if self.path.startswith('/api/foto/'):
                ident = self.path.removeprefix('/api/foto/')
                if coincide(FOTO_ID, ident):
                    try:
                        return self.respuesta(foto(ident), 'image/jpeg')
                    except ValueError:
                        pass
                    except Exception:
                        return self.json({'error': 'Firestore no disponible'}, 503)
            self.send_error(404)

        def do_POST(self):
            nonlocal ultima_prueba
            if self.path == '/api/diagnostico/buzzer':
                if (not permitir_diagnostico or not self.host_valido()
                        or self.headers.get('Origin') not in v2.ORIGENES
                        or not secrets.compare_digest(self.headers.get('X-SafeDrop-Diagnostico', ''), token_diag)):
                    return self.json({'error': 'Prueba no autorizada'}, 403)
                if (self.headers.get('Content-Type') != 'application/json'
                        or self.headers.get('Content-Length') != '2' or self.headers.get('Transfer-Encoding')):
                    return self.json({'error': 'Solicitud invalida'}, 400)
                self.connection.settimeout(5)
                try:
                    if self.rfile.read(2) != b'{}':
                        return self.json({'error': 'Solicitud invalida'}, 400)
                except OSError:
                    return
                ahora = time.monotonic()
                if ahora - ultima_prueba < 10:
                    return self.json({'error': 'Espera 10 segundos entre pruebas'}, 429)
                ultima_prueba = ahora
                try:
                    publicar_buzzer()
                except Exception as exc:
                    print('Diagnostico buzzer:', type(exc).__name__, flush=True)
                    return self.json({'error': 'Broker local no disponible'}, 503)
                return self.json({'mensaje': 'Broker recibio la orden. Confirma el pitido fisicamente.'})
            if not permitir_pases:
                return self.json({'error': 'Emision deshabilitada'}, 403)
            return super().do_POST()

    return Handler

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument('--pases-ensayo', action='store_true', help='Emision local de ensayo V4.1')
    modos.add_argument('--pases-v42', action='store_true', help='Emision local V4.2 sin apertura')
    modos.add_argument('--pases-v50', action='store_true', help='Emision local para integracion supervisada')
    parser.add_argument('--diagnostico-local', action='store_true', help='Habilita prueba supervisada de buzzer con broker local')
    args = parser.parse_args()
    if args.pases_v50 and os.getenv('SAFEDROP_V50') != 'SI':
        parser.error('Usa el modo integrado del lanzador')
    db = conectar()
    with HTTPServer((HOST, PORT), crear_handler(db, args.pases_ensayo or args.pases_v42 or args.pases_v50, args.diagnostico_local, args.pases_v42, os.getenv('SAFEDROP_VISTA_TOKEN', ''), args.pases_v50)) as servidor:
        print('SafeDrop Dashboard', 'integrado' if args.pases_v50 else 'sin apertura', ': http://127.0.0.1:8083/', flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            print('Dashboard detenido.')

if __name__ == '__main__':
    main()
