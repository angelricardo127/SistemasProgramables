# ============================================
# Proyecto: SafeDrop IA
# Archivo: test_base_qr.py
# Objetivo: Probar vigencia y uso unico de los pases QR.
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# Proyecto: SafeDrop | Equipo 09
# Objetivo: Probar vigencia y uso unico de los pases QR.
# Integrantes: Alan Medina Rivas - 23240426; Victor Hugo Ojeda Cabrera - 23240390
# Sistemas Programables - ISC TecNM Leon | ago-dic-2026
"""Pruebas sin placa ni red; py -m unittest test_base_qr.py"""
import tempfile
import unittest
from pathlib import Path
from qr_autorizacion_http import crear_pase, validar_y_consumir

class Autorizacion(unittest.TestCase):
    def test_valido_unico(self):
        with tempfile.TemporaryDirectory() as carpeta:
            db = Path(carpeta) / "test.sqlite3"
            pase, _ = crear_pase(minutos=5, db_path=db, ahora=1000)
            self.assertEqual(validar_y_consumir(pase, db_path=db, ahora=1050),
                             (True, "AUTORIZADO"))
            self.assertEqual(validar_y_consumir(pase, db_path=db, ahora=1060),
                             (False, "YA_UTILIZADO"))
    def test_caducado(self):
        with tempfile.TemporaryDirectory() as carpeta:
            db = Path(carpeta) / "test.sqlite3"
            pase, _ = crear_pase(minutos=1, db_path=db, ahora=1000)
            self.assertEqual(validar_y_consumir(pase, db_path=db, ahora=1060),
                             (False, "CADUCADO"))
    def test_desconocido(self):
        with tempfile.TemporaryDirectory() as carpeta:
            db = Path(carpeta) / "test.sqlite3"
            self.assertEqual(validar_y_consumir("SD-ABC", db_path=db),
                             (False, "DESCONOCIDO"))

if __name__ == "__main__":
    unittest.main()
