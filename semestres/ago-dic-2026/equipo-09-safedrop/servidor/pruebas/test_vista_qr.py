# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar la vista previa de QR.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

"""Pruebas de la vista efimera sin ESP32 ni Firebase."""
import unittest
from vista_qr import Vista, DEMANDA, VIGENCIA
class VistaTest(unittest.TestCase):
    def setUp(self):
        self.t = 100
        self.vista = Vista(lambda: self.t)
        self.jpg = b'\xff\xd8prueba\xff\xd9'

    def test_sin_demanda_no_conserva(self):
        self.assertFalse(self.vista.publicar(self.jpg, 'GUIA'))
        self.assertIsNone(self.vista.frame)

    def test_demanda_y_actualizacion(self):
        self.assertIsNone(self.vista.pedir())
        self.assertTrue(self.vista.publicar(self.jpg, 'GUIA'))
        self.t += 2
        self.assertEqual(self.vista.pedir(), (self.jpg, 'GUIA', 2))
        self.assertTrue(self.vista.publicar(self.jpg, 'CAPTURA'))
        self.assertEqual(self.vista.pedir()[1], 'CAPTURA')
        self.vista.limpiar()
        self.assertIsNone(self.vista.pedir())

    def test_caducidad_y_pausa(self):
        self.vista.pedir()
        self.vista.publicar(self.jpg, 'GUIA')
        self.t += DEMANDA
        self.assertFalse(self.vista.activa())
        self.assertIsNone(self.vista.frame)
        self.vista.pedir()
        self.vista.publicar(self.jpg, 'GUIA')
        self.t += VIGENCIA + 1
        self.assertIsNone(self.vista.pedir())

    def test_rechaza_imagen_invalida(self):
        self.vista.pedir()
        self.assertFalse(self.vista.publicar(b'no jpg', 'GUIA'))
        self.assertFalse(self.vista.publicar(self.jpg, 'OTRO'))
        self.assertIsNone(self.vista.pedir())

if __name__ == '__main__':
    unittest.main()
