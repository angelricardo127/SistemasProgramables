# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar el historial de actividad.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Pruebas V4.5 de indicadores y actividad, sin Firebase ni hardware."""
import unittest
from actividad import resumen_actividad

def bloque(datos, error=None):
    return {'datos': datos, 'error': error}

class ActividadTest(unittest.TestCase):
    def test_indicadores_recientes(self):
        v = [{'id':'a','qr_autorizado_v42':True,'cantidad_imagenes':4},
             {'id':'b','qr_autorizado_ensayo':True,'qr_autorizado_v42':True,'cantidad_imagenes':2},
             {'id':'c','cantidad_imagenes':0}]
        a = resumen_actividad(bloque(v),bloque([{}]))
        self.assertEqual(a['indicadores'], {'visitas':3,'autorizadas':2,'imagenes':6,'depositos':1})
        self.assertFalse(a['parcial'])

    def test_ausencia_no_es_cero(self):
        a = resumen_actividad(bloque(None),bloque([]))
        self.assertIsNone(a['indicadores']['visitas'])
        self.assertIsNone(a['indicadores']['autorizadas'])
        self.assertEqual(a['indicadores']['depositos'],0)
        self.assertTrue(a['parcial'])

    def test_limites_de_registros(self):
        a = resumen_actividad(bloque([{}]*12),bloque([{}]*15))
        self.assertEqual(a['indicadores']['visitas'],10)
        self.assertEqual(a['indicadores']['depositos'],10)
        self.assertEqual(len(a['eventos']),20)

    def test_orden_y_vinculo_explicito(self):
        v = {'id':'a','inicio':'2026-12-02T12:00:00-06:00','estado':'FINALIZADA',
             'fotos':[{'hora':'2026-12-02T18:00:03Z','resultado_qr_v42':'AUTORIZADO_V42_SIN_APERTURA'},
                      {'hora':'2026-12-02T18:00:04Z','resultado_qr_v42':'SIN_QR'}]}
        e = {'fecha_pc':'2026-12-02T18:00:05Z','fecha_bloqueo_pc':'2026-12-02T18:00:06Z',
             'estado':'BLOQUEO_ORDENADO','peso_paquete_estimado_g':123.5,'visita_id':'a',
             'asociacion_visita':'COINCIDENCIA_EN_VISITA_ACTIVA'}
        a = resumen_actividad(bloque([v]),bloque([e]))
        self.assertEqual([r['tipo'] for r in a['eventos']],['Orden de bloqueo','Depósito reportado','QR','Visita'])
        self.assertEqual(a['eventos'][1]['peso'],123.5)
        self.assertTrue(all(r['id']=='a' for r in a['eventos']))
        self.assertEqual(a['eventos'][-1]['t'],'2026-12-02T18:00:00+00:00')

    def test_sin_vinculo_ni_bloqueo_inferido(self):
        e = {'visita_id':'a','estado':'DEPOSITO_DETECTADO','fecha_bloqueo_pc':'2026-12-02T18:00:06Z'}
        a = resumen_actividad(bloque([]),bloque([e]))
        self.assertEqual(len(a['eventos']),1)
        self.assertIsNone(a['eventos'][0]['id'])

    def test_cache_parcial_y_datos_invalidos(self):
        v = {'inicio':'sin fecha','cantidad_imagenes':True,'qr_autorizado_v42':'true','fotos':[None]}
        a = resumen_actividad(bloque([v],'error'),bloque([{'peso_paquete_estimado_g':float('nan')}]))
        self.assertTrue(a['parcial'])
        self.assertEqual(a['indicadores']['autorizadas'],0)
        self.assertEqual(a['indicadores']['imagenes'],0)
        self.assertTrue(all(r['t'] is None and r['peso'] is None for r in a['eventos']))

if __name__ == '__main__':
    unittest.main()
