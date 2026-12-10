# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar las métricas de rendimiento.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Pruebas V4.4 sin hardware ni Firebase real."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from rendimiento import siguiente_captura, espacio_suficiente, jpeg_acotado, MAX_JPG
from evidencias_firebase import sincronizar_archivo

class RendimientoTest(unittest.TestCase):
    def test_pausa_y_cadencia(self):
        self.assertEqual(siguiente_captura(10, 10.5),12)
        self.assertEqual(siguiente_captura(10, 15),15.75)
        self.assertEqual(siguiente_captura(10, 15, False),17)

    def test_espacio(self):
        with patch('rendimiento.shutil.disk_usage') as uso:
            uso.return_value.free=99
            self.assertFalse(espacio_suficiente('a',minimo=100))
            uso.return_value.free=100
            self.assertTrue(espacio_suficiente('a','b',minimo=100))
            uso.side_effect=[Mock(free=100),Mock(free=99)]
            self.assertFalse(espacio_suficiente('a','b',minimo=100))

    def test_jpeg_recomprime(self):
        bueno=b'\xff\xd8ok\xff\xd9'
        encoder=Mock(side_effect=[b'\xff\xd8'+b'x'*MAX_JPG+b'\xff\xd9',bueno])
        self.assertEqual(jpeg_acotado(encoder),bueno)
        self.assertEqual([c.args[0] for c in encoder.call_args_list],[75,65])

    def test_jpeg_rechaza(self):
        encoder=Mock(return_value=b'no jpg')
        self.assertIsNone(jpeg_acotado(encoder))
        self.assertEqual(encoder.call_count,4)

class SubidaTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run='20261202T120000_abcdef'
        self.vid='0123456789'
        self.carpeta=Path(tmp.name)/self.run
        self.carpeta.mkdir()
        self.archivo=self.carpeta/(self.vid+'.json')
        self.doc={'id':self.vid,'inicio':'2026-12-02T12:00:00+00:00','estado':'ACTIVA','fotos':[]}
        self.db=Mock()
        self.h={}
        self.f={}

    def foto(self,n):
        nombre=self.vid+'_%02d.jpg'%n
        (self.carpeta/nombre).write_bytes(b'\xff\xd8ok\xff\xd9')
        self.doc['fotos'].append({'hora':'2026-12-02T12:00:05+00:00','personas':1,
            'confianzas_pct':[90.0],'qr':False,'archivo':self.run+'/'+nombre})

    def subir(self):
        self.archivo.write_text(json.dumps(self.doc),encoding='utf-8')
        return sincronizar_archivo(self.db,self.carpeta,self.archivo,self.h,self.f)

    def test_solo_nuevas_y_estado(self):
        self.foto(1)
        self.assertEqual(self.subir()[2],1)
        self.assertIsNone(self.subir())
        self.foto(2)
        self.assertEqual(self.subir()[2],1)
        self.doc['estado']='FINALIZADA'
        self.assertEqual(self.subir()[2],0)
        self.assertEqual(self.db.batch.return_value.set.call_count,5)
        self.assertEqual(self.db.batch.return_value.commit.call_count,3)

    def test_reintento_no_marca_antes_del_commit(self):
        self.foto(1)
        self.db.batch.return_value.commit.side_effect=RuntimeError('fallo')
        with self.assertRaises(RuntimeError):
            self.subir()
        self.assertFalse(self.h)
        self.assertFalse(self.f)
        self.db.batch.return_value.commit.side_effect=None
        self.assertEqual(self.subir()[2],1)

    def test_foto_modificada_se_reenvia_con_json_modificado(self):
        self.foto(1)
        self.subir()
        (self.carpeta/(self.vid+'_01.jpg')).write_bytes(b'\xff\xd8otro\xff\xd9')
        self.doc['estado']='FINALIZADA'
        self.assertEqual(self.subir()[2],1)

if __name__ == '__main__':
    unittest.main()
