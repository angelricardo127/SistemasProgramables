# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar el historial de visitas.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Pruebas locales V4.3, sin red ni hardware."""
import tempfile
import unittest
from pathlib import Path
from historial import guardar_autorizacion, escribir_contexto, limpiar_contexto, visita_activa
from monitor_firebase import Monitor, PAQUETE, SEGURO

class HistorialTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.run = '20261202T120000_abcdef'
        self.vid = '0123456789'

    def test_contexto_y_caducidad(self):
        escribir_contexto(self.run,self.vid,100,200,self.base)
        self.assertIsNone(visita_activa(self.run,99,self.base))
        self.assertEqual(visita_activa(self.run,150,self.base),self.run+'_'+self.vid)
        self.assertIsNone(visita_activa(self.run,200,self.base))
        self.assertIsNone(visita_activa('20261202T120000_abcdee',150,self.base))
        limpiar_contexto(self.run,self.base)
        self.assertIsNone(visita_activa(self.run,150,self.base))

    def test_foto_local(self):
        jpg = b'\xff\xd8prueba\xff\xd9'
        ruta = guardar_autorizacion(self.run,self.vid,1,jpg,self.base)
        self.assertEqual(ruta.read_bytes(),jpg)
        self.assertEqual(ruta.parent,self.base/'evidencias_qr_local'/self.run)
        with self.assertRaises(FileExistsError):
            guardar_autorizacion(self.run,self.vid,1,jpg,self.base)
        with self.assertRaises(ValueError):
            guardar_autorizacion('../otro',self.vid,1,jpg,self.base)

    def test_deposito_vinculado_sin_confirmar_cierre(self):
        from unittest.mock import patch
        m = Monitor(self.run)
        with patch('monitor_firebase.visita_activa', return_value=self.run+'_'+self.vid):
            m.mensaje(PAQUETE,'DEPOSITO_DETECTADO',ahora=150)
        _,_,d = m.cola[-1]
        self.assertEqual(d['visita_id'],self.run+'_'+self.vid)
        self.assertEqual(d['asociacion_visita'],'COINCIDENCIA_EN_VISITA_ACTIVA')
        self.assertFalse(d['cierre_fisico_verificado'])

    def test_deposito_sin_visita(self):
        m = Monitor()
        m.mensaje(PAQUETE,'DEPOSITO_DETECTADO',ahora=150)
        _,_,d=m.cola[-1]
        self.assertIsNone(d['visita_id'])
        self.assertEqual(d['asociacion_visita'],'SIN_VINCULO')

    def test_evento_retenido_no_registra(self):
        m=Monitor()
        m.mensaje(PAQUETE,'DEPOSITO_DETECTADO',retenido=True)
        self.assertFalse(m.cola)

if __name__ == '__main__':
    unittest.main()
