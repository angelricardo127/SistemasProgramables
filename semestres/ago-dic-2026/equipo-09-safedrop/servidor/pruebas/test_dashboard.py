# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar las funciones del dashboard.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# Proyecto: SafeDrop IA V4.1 | Equipo 09
# Objetivo: Pruebas sin hardware ni Firebase de los nuevos cambios.
# Alan Medina Rivas; Victor Hugo Ojeda Cabrera
import http.client
import json
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from http.server import HTTPServer

import evidencias_firebase as ev
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'interfaz'))
import dashboard as panel


class ContinuidadTest(unittest.TestCase):
    def test_sincroniza_mas_de_diez(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            sesion = '20261202T120000_abcdef'
            carpeta = base / sesion
            carpeta.mkdir()
            for i in range(11):
                vid = f'{i:010x}'
                (carpeta / (vid + '.json')).write_text(json.dumps({
                    'id': vid, 'inicio': '2026-12-02T12:00:00+00:00',
                    'estado': 'FINALIZADA', 'fotos': []}), encoding='utf-8')
            db = Mock()
            with patch.object(ev, 'BASE', base), patch.object(
                    ev.time, 'sleep', side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    ev.sincronizar(db, sesion)
            self.assertEqual(db.batch.return_value.commit.call_count, 11)


class DiagnosticoTest(unittest.TestCase):
    def test_importa_implementacion_v2(self):
        esperado = Path(panel.__file__).resolve().with_name('dashboard_base.py')
        self.assertEqual(Path(panel.v2.__file__).resolve(), esperado)
        self.assertTrue(callable(panel.v2.Consulta))
        self.assertTrue(callable(panel.v2.crear_handler))

    def iniciar(self, habilitar, pases=False, v42=False, token_vista=''):
        srv = HTTPServer(('127.0.0.1', 0),
                         panel.crear_handler(Mock(), pases, habilitar, v42, token_vista))
        hilo = threading.Thread(target=srv.serve_forever, daemon=True)
        hilo.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(hilo.join, 2)
        self.addCleanup(srv.shutdown)
        self.puerto = srv.server_address[1]

    def peticion(self, metodo, ruta, cuerpo=None, extras=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.puerto, timeout=3)
        try:
            cab = {'Host': '127.0.0.1:8083'}
            cab.update(extras or {})
            conn.request(metodo, ruta, body=cuerpo, headers=cab)
            r = conn.getresponse()
            return r.status, r.read().decode('utf-8')
        finally:
            conn.close()

    def cabeceras(self):
        _, html = self.peticion('GET', '/')
        token = re.search(r"'X-SafeDrop-Diagnostico':'([^']+)'", html).group(1)
        return {'Origin': 'http://127.0.0.1:8083',
                'Content-Type': 'application/json',
                'X-SafeDrop-Diagnostico': token}

    def test_v42_html_y_emision_aislada(self):
        with patch.object(panel, 'emitir_v42', return_value=(b'prueba', '2030-01-01T00:00:00+00:00')) as emitir, patch.object(panel, 'emitir_ensayo') as antiguo:
            self.iniciar(False, pases=True, v42=True)
            status, html = self.peticion('GET', '/')
            self.assertEqual(status, 200)
            self.assertIn('id="diagnostico"', html)
            self.assertIn('Pases QR · V4.2', html)
            self.assertNotIn('__MODO_PASE__', html)
            token = re.search(r"'X-SafeDrop-Token':'([^']+)'", html).group(1)
            cab = {'Origin': 'http://127.0.0.1:8083', 'Content-Type': 'application/json',
                   'X-SafeDrop-Token': token}
            self.assertEqual(self.peticion('POST', '/api/pase', '{}', cab)[0], 200)
            emitir.assert_called_once()
            antiguo.assert_not_called()
            status, cuerpo = self.peticion('GET', '/api/salud')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(cuerpo)['modo_qr'], 'V42')

    def test_v45_resumen_y_filtros_sin_consultas_extra(self):
        self.iniciar(False)
        estado, html = self.peticion('GET', '/')
        self.assertEqual(estado, 200)
        for id_ in ('indicadores','desde','hasta','tipoEvento','resultadoEvento','exportarActividad'):
            self.assertIn('id="'+id_+'"',html)
        self.assertIn('Centro de monitoreo V4.5',html)
        cache = {'datos': [], 'error': None}
        with patch.object(panel.v2.Consulta, 'cargar', return_value=cache) as cargar:
            status, cuerpo = self.peticion('GET','/api/resumen')
            self.assertEqual(status,200)
            self.assertEqual(cargar.call_count,4)
            self.assertEqual(json.loads(cuerpo)['actividad']['indicadores']['visitas'],0)
        status, cuerpo = self.peticion('GET','/api/salud')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(cuerpo)['revision'],'4.5')

    def test_vista_no_disponible_en_consulta(self):
        self.iniciar(False)
        _, html = self.peticion('GET', '/')
        self.assertIn('const vistaHabilitada=false;', html)
        with patch.object(panel, 'consultar_vista') as consulta:
            self.assertEqual(self.peticion('GET', '/api/vista-qr')[0], 403)
            consulta.assert_not_called()

    def test_vista_local_token_y_espera(self):
        self.iniciar(False, pases=True, v42=True, token_vista='token-interno')
        _, html = self.peticion('GET', '/')
        self.assertIn('const vistaHabilitada=true;', html)
        self.assertIn('id="vistaqr"', html)
        self.assertNotIn('token-interno', html)
        token = re.search(r"'X-SafeDrop-Vista':'([^']+)'", html).group(1)
        with patch.object(panel, 'consultar_vista', return_value=None) as consulta:
            self.assertEqual(self.peticion('GET', '/api/vista-qr')[0], 403)
            consulta.assert_not_called()
            self.assertEqual(self.peticion('GET', '/api/vista-qr',
                extras={'X-SafeDrop-Vista': token})[0], 204)
            consulta.assert_called_once_with('token-interno')

    def test_desactivado(self):
        self.iniciar(False)
        with patch.object(panel, 'publicar_buzzer') as publicar:
            status, _ = self.peticion('POST', '/api/diagnostico/buzzer', '{}',
                                      self.cabeceras())
            self.assertEqual(status, 403)
            publicar.assert_not_called()

    def test_token_y_limite(self):
        self.iniciar(True)
        with patch.object(panel, 'publicar_buzzer') as publicar:
            cab = self.cabeceras()
            self.assertEqual(self.peticion('POST', '/api/diagnostico/buzzer',
                                           '{}')[0], 403)
            self.assertEqual(self.peticion('POST', '/api/diagnostico/buzzer',
                                           '{}', cab)[0], 200)
            self.assertEqual(self.peticion('POST', '/api/diagnostico/buzzer',
                                           '{}', cab)[0], 429)
            publicar.assert_called_once()

    def test_no_comandos_arbitrarios(self):
        self.iniciar(True)
        with patch.object(panel, 'publicar_buzzer') as publicar:
            cab = self.cabeceras()
            self.assertEqual(self.peticion('POST', '/api/diagnostico/rele',
                                           '{}', cab)[0], 403)
            self.assertEqual(self.peticion('POST', '/api/diagnostico/buzzer',
                                           '{"cmd":"ABRIR"}', cab)[0], 400)
            publicar.assert_not_called()


if __name__ == '__main__':
    unittest.main()
