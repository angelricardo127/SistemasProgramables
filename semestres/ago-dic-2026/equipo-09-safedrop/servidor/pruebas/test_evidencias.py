# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar el almacenamiento de evidencias.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA V4
# Archivo: test_evidencias.py
# Objetivo: Probar validacion de evidencias sin red ni credenciales.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
import json
import tempfile
import unittest
from pathlib import Path
from evidencias_firebase import preparar, MAX_JPG

class EvidenciasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run = '20261202T120000_abcdef'
        self.vid = '0123456789'
        self.carpeta = Path(self.tmp.name) / self.run
        self.carpeta.mkdir()
        self.json = self.carpeta / (self.vid + '.json')
        self.jpg = self.carpeta / (self.vid + '_01.jpg')
        # Marcadores sinteticos: esta prueba no verifica decodificacion JPEG.
        self.jpg.write_bytes(b'\xff\xd8abc\xff\xd9')
        self.doc = {'id': self.vid, 'inicio': '2026-12-02T12:00:00+00:00',
                    'estado': 'ACTIVA', 'fotos': [
                    {'hora': '2026-12-02T12:00:05+00:00', 'personas': 1,
                     'confianzas_pct': [92.1], 'qr': False,
                     'archivo': self.run + '/' + self.jpg.name}]}

    def preparar(self):
        self.json.write_text(json.dumps(self.doc), encoding='utf-8')
        return preparar(self.carpeta, self.json)

    def test_id_y_datos(self):
        ident, doc, imgs = self.preparar()
        self.assertEqual(ident, self.run + '_' + self.vid)
        self.assertEqual(doc['cantidad_imagenes'], 1)
        self.assertEqual(len(imgs), 1)
        self.assertEqual(next(iter(imgs.values()))['jpeg'], self.jpg.read_bytes())
        self.assertNotIn('archivo', doc['fotos'][0])

    def test_qr_no_subido(self):
        self.doc['fotos'][0]['qr'] = True
        _, doc, imgs = self.preparar()
        self.assertFalse(imgs)
        self.assertNotIn('foto_id', doc['fotos'][0])

    def test_autorizacion_v42_sin_foto_ni_entrega(self):
        self.doc['modo_qr'] = 'V42'
        self.doc['fotos'][0].update(qr=True, resultado_qr_v42='AUTORIZADO_V42_SIN_APERTURA')
        _, doc, imgs = self.preparar()
        self.assertTrue(doc['qr_autorizado_v42'])
        self.assertFalse(doc['qr_autorizado_ensayo'])
        self.assertEqual(doc['actuacion'], 'DESHABILITADA')
        self.assertEqual(doc['fotos'][0]['resultado_qr_v42'], 'AUTORIZADO_V42_SIN_APERTURA')
        self.assertFalse(imgs)

    def test_v42_rechaza_autorizacion_sin_qr(self):
        self.doc['modo_qr'] = 'V42'
        self.doc['fotos'][0]['resultado_qr_v42'] = 'AUTORIZADO_V42_SIN_APERTURA'
        with self.assertRaises(ValueError):
            self.preparar()

    def test_ruta_externa(self):
        self.doc['fotos'][0]['archivo'] = '../' + self.jpg.name
        with self.assertRaises(ValueError):
            self.preparar()

    def test_limite_jpg(self):
        self.jpg.write_bytes(b'\xff\xd8' + b'x' * MAX_JPG + b'\xff\xd9')
        with self.assertRaises(ValueError):
            self.preparar()

    def test_limite_fotos(self):
        self.doc['fotos'] *= 6
        with self.assertRaises(ValueError):
            self.preparar()

    def test_fecha_sin_zona(self):
        self.doc['inicio'] = '2026-12-02T12:00:00'
        with self.assertRaises(ValueError):
            self.preparar()

if __name__ == '__main__':
    unittest.main()
