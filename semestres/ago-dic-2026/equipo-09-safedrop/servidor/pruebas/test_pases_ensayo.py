# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar el ciclo de pases de prueba.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

# ============================================
# Proyecto: SafeDrop IA V4
# Archivo: test_pases_ensayo.py
# Objetivo: Probar QR automatico sin hardware ni base real.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================
import tempfile
import unittest
from pathlib import Path
from qr_ensayo import crear_pase_ensayo, evaluar_qr

class QRV4Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'ensayo.sqlite3'
        self.codigo, self.vence = crear_pase_ensayo(1, self.db, ahora=100)

    def evaluar(self, codigos, autorizada=False, ahora=101):
        return evaluar_qr(codigos, autorizada, self.db, ahora)

    def test_valido_y_reutilizado(self):
        self.assertEqual(self.evaluar([self.codigo]), 'AUTORIZADO_ENSAYO')
        self.assertEqual(self.evaluar([self.codigo]), 'YA_UTILIZADO')

    def test_caducado(self):
        self.assertEqual(self.evaluar([self.codigo], ahora=self.vence), 'CADUCADO')

    def test_desconocido(self):
        self.assertEqual(self.evaluar(['SD-ENSAYO-desconocido']), 'DESCONOCIDO')

    def test_qr_normal_rechazado(self):
        self.assertEqual(self.evaluar(['SD-pase-real']), 'NO_ES_PASE_ENSAYO')

    def test_multiple_no_consume(self):
        self.assertEqual(self.evaluar([self.codigo, 'otro']), 'MULTIPLES_QR')
        self.assertEqual(self.evaluar([self.codigo]), 'AUTORIZADO_ENSAYO')

    def test_visita_autorizada_no_consume(self):
        self.assertEqual(self.evaluar([self.codigo], True), 'VISITA_YA_AUTORIZADA')
        self.assertEqual(self.evaluar([self.codigo]), 'AUTORIZADO_ENSAYO')

    def test_sin_qr(self):
        self.assertEqual(self.evaluar([]), 'SIN_QR')

if __name__ == '__main__':
    unittest.main()
