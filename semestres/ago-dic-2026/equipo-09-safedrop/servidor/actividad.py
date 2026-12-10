# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Organizar y filtrar eventos de actividad.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Resumen V4.5 derivado exclusivamente de las consultas recientes existentes."""
from datetime import datetime, timezone
import math

def registros(bloque):
    datos = bloque.get('datos')
    if not isinstance(datos, list):
        return None
    return [r for r in datos[:10] if isinstance(r, dict)]

def fecha(valor):
    if not isinstance(valor, str):
        return None
    try:
        d = datetime.fromisoformat(valor.replace('Z', '+00:00'))
        if d.tzinfo is None:
            return None
        return d.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return None

def texto(valor):
    return valor[:160] if isinstance(valor, str) else None

def peso(valor):
    return valor if type(valor) in (float, int) and math.isfinite(valor) else None

def resumen_actividad(visitas, entregas):
    vv, ee = registros(visitas), registros(entregas)
    parcial = bool(visitas.get('error') or entregas.get('error') or vv is None or ee is None)
    eventos = []
    def agregar(t, tipo, estado, p, ident):
        eventos.append({'t': fecha(t), 'tipo': tipo, 'estado': texto(estado),
                        'peso': peso(p), 'id': texto(ident)})
    for v in vv or []:
        agregar(v.get('inicio'), 'Visita', v.get('estado'), None, v.get('id'))
        fotos = v.get('fotos')
        for f in (fotos[:5] if isinstance(fotos, list) else []):
            if not isinstance(f, dict):
                continue
            resultado = f.get('resultado_qr_v50') or f.get('resultado_qr_v42') or f.get('resultado_qr_ensayo')
            if isinstance(resultado, str) and resultado not in ('SIN_QR', 'NO_EVALUADO'):
                agregar(f.get('hora'), 'QR', resultado, None, v.get('id'))
            if f.get('resultado_qr_v50') == 'AUTORIZADO_V50':
                agregar(f.get('hora'), 'Solicitud de seguro', f.get('actuacion_v50'), None, v.get('id'))
    for e in ee or []:
        ident = e.get('visita_id') if e.get('asociacion_visita') in ('COINCIDENCIA_EN_VISITA_ACTIVA','VINCULO_CONTROLADOR_V5') else None
        agregar(e.get('fecha_pc'), 'Depósito reportado', e.get('estado'),
                e.get('peso_paquete_estimado_g'), ident)
        if e.get('fecha_cancelacion_pc') and e.get('motivo_cancelacion') == 'PESO_NO_CONFIRMADO':
            agregar(e['fecha_cancelacion_pc'], 'Cancelación de bloqueo', 'PESO_NO_CONFIRMADO', None, ident)
        if e.get('fecha_bloqueo_pc') and e.get('estado') == 'BLOQUEO_ORDENADO':
            agregar(e['fecha_bloqueo_pc'], 'Orden de bloqueo', e['estado'], None, ident)
    eventos.sort(key=lambda e: e['t'] or '', reverse=True)
    indicadores = {
        'visitas': len(vv) if vv is not None else None,
        'autorizadas': sum(v.get('qr_autorizado_v50') is True or v.get('qr_autorizado_v42') is True or v.get('qr_autorizado_ensayo') is True
                           for v in vv) if vv is not None else None,
        'imagenes': sum(n for v in vv if type(n := v.get('cantidad_imagenes')) is int and 0 <= n <= 5)
                    if vv is not None else None,
        'depositos': len(ee) if ee is not None else None,
    }
    return {'eventos': eventos, 'indicadores': indicadores, 'parcial': parcial}
