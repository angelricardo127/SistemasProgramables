# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar la validación de pases.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Pruebas V4.2 sin hardware ni servicios externos."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from qr_autorizacion_http import conectar_bd
from qr_validacion import crear_pase_v42, evaluar_v42, huella

class QRV42Test(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'test.sqlite3'

    def pase(self):
        return crear_pase_v42(1, self.db, 100)[0]

    def evaluar(self, codigos, autorizada=False, ahora=101):
        return evaluar_v42(codigos, autorizada, self.db, ahora)

    def test_consumo_y_reuso(self):
        p = self.pase()
        self.assertEqual(self.evaluar([p]), 'AUTORIZADO_V42_SIN_APERTURA')
        self.assertEqual(self.evaluar([p]), 'YA_UTILIZADO')

    def test_caducidad(self):
        self.assertEqual(self.evaluar([self.pase()], ahora=160), 'CADUCADO')

    def test_aislamiento_y_desconocido(self):
        self.assertEqual(self.evaluar(['SD-ENSAYO-abc']), 'FORMATO_INVALIDO')
        self.assertEqual(self.evaluar(['SD-abc']), 'FORMATO_INVALIDO')
        self.assertEqual(self.evaluar(['SD-V42-'+'A'*27]), 'DESCONOCIDO')
        self.assertEqual(self.evaluar([]), 'SIN_QR')

    def test_multiples_y_visita_ya_autorizada(self):
        p, q = self.pase(), self.pase()
        self.assertEqual(self.evaluar([p,q]), 'MULTIPLES_QR')
        self.assertEqual(self.evaluar([p], True), 'VISITA_YA_AUTORIZADA')
        self.assertEqual(self.evaluar([p,p]), 'AUTORIZADO_V42_SIN_APERTURA')
        self.assertEqual(self.evaluar([q]), 'AUTORIZADO_V42_SIN_APERTURA')

    def test_no_guarda_token(self):
        p = self.pase()
        with closing(conectar_bd(self.db)) as bd:
            valor = bd.execute('SELECT codigo FROM pases').fetchone()[0]
        self.assertEqual(valor, huella(p))
        self.assertNotEqual(valor, p)

    def test_concurrencia(self):
        p = self.pase()
        with ThreadPoolExecutor(max_workers=2) as pool:
            r = list(pool.map(lambda _: self.evaluar([p]), range(2)))
        self.assertCountEqual(r, ['AUTORIZADO_V42_SIN_APERTURA', 'YA_UTILIZADO'])

    def test_vigencia_invalida(self):
        for n in (0,61,True,'30'):
            with self.assertRaises(ValueError):
                crear_pase_v42(n, self.db, 100)

if __name__ == '__main__':
    unittest.main()
