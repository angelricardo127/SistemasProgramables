# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Verificar el protocolo y la lógica del seguro.
# Integrantes: Alan Medina Rivas (23240426); Víctor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM León | ago-dic-2026

import importlib.util
import tempfile
import unittest
from pathlib import Path
import hmac
import hashlib
from autorizacion_qr import crear_pase_v50, evaluar_v50
from control_servo import firma, validar_ack

p=Path(__file__).resolve().parents[2]/'firmware'/'seguro.py'
spec=importlib.util.spec_from_file_location('protocolo_esp',p)
esp=importlib.util.module_from_spec(spec)
spec.loader.exec_module(esp)

class SeguroTest(unittest.TestCase):
    def setUp(self):
        self.key=b'k'*32
        self.r=esp.Reto(self.key,lambda n:b'z'*n)
        self.vid=b'20261202T120000_abcdef_0123456789'
    def orden(self,nonce):
        cuerpo=b'ABRIR|'+nonce+b'|'+self.vid
        return cuerpo+b'|'+firma(self.key,cuerpo)
    def test_firma_compatible(self):
        self.assertEqual(esp.firma(self.key,b'hola'),firma(self.key,b'hola'))
    def test_reto_un_solo_uso(self):
        n=self.r.emitir(100)
        d=self.orden(n)
        self.assertEqual(self.r.aceptar(d,101,lambda a,b:a-b),(b'ABRIR',n,self.vid))
        self.assertIsNone(self.r.aceptar(d,102,lambda a,b:a-b))
    def test_rechazo_sin_firma_o_vencido(self):
        n=self.r.emitir(100)
        self.assertIsNone(self.r.aceptar(b'ABRIR',101,lambda a,b:a-b))
        self.assertIsNone(self.r.aceptar(self.orden(n)[:-1]+b'Z',101,lambda a,b:a-b))
        self.assertIsNone(self.r.aceptar(self.orden(n),8101,lambda a,b:a-b))
    def test_ack_firmado(self):
        n=self.r.emitir(100)
        cuerpo=b'ACK|'+n+b'|'+self.vid+b'|APERTURA_ORDENADA'
        self.assertEqual(validar_ack(self.key,cuerpo+b'|'+esp.firma(self.key,cuerpo),n,self.vid),'APERTURA_ORDENADA')
        self.assertIsNone(validar_ack(self.key,cuerpo+b'|'+b'0'*64,n,self.vid))
    def test_pases_separados(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'pases.sqlite3'
            p,_=crear_pase_v50(1,db,100)
            self.assertEqual(evaluar_v50(['SD-V42-'+'A'*27],False,db,101),'FORMATO_INVALIDO')
            self.assertEqual(evaluar_v50([p],False,db,101),'AUTORIZADO_V50')
            self.assertEqual(evaluar_v50([p],False,db,101),'YA_UTILIZADO')
    def test_deposito_vinculado_por_controlador(self):
        from monitor_firebase import Monitor, SEGURO, PAQUETE, PAQUETE_DATOS
        m=Monitor('20261202T120000_abcdef')
        m.mensaje(SEGURO,'ABIERTA',ahora=100)
        m.mensaje(PAQUETE_DATOS,'{"peso_base_g":-13,"peso_total_g":190,"visita_id":"20261202T120000_abcdef_0123456789"}',ahora=130)
        m.mensaje(PAQUETE,'DEPOSITO_DETECTADO',ahora=131)
        d=m.cola[-1][2]
        self.assertEqual(d['visita_id'],self.vid.decode())
        self.assertEqual(d['asociacion_visita'],'VINCULO_CONTROLADOR_V5')
        self.assertEqual(d['peso_paquete_estimado_g'],203)
        m.mensaje(SEGURO,'CERRADA',ahora=141)
        self.assertEqual(m.cola[-1][2]['estado'],'BLOQUEO_ORDENADO')
        self.assertFalse(m.cola[-1][2]['cierre_fisico_verificado'])

    def test_deposito_vigente(self):
        self.assertTrue(esp.deposito_vigente(0,100,102,2000))
        self.assertTrue(esp.deposito_vigente(-10,30,35,6000))
        self.assertFalse(esp.deposito_vigente(0,100,94,2000))

    def test_deposito_retirado_o_sin_peso(self):
        self.assertFalse(esp.deposito_vigente(0,100,0,100))
        self.assertFalse(esp.deposito_vigente(0,100,None,None))
        self.assertFalse(esp.deposito_vigente(0,100,float('nan'),100))

    def test_deposito_obsoleto(self):
        self.assertFalse(esp.deposito_vigente(0,100,100,6001))
        self.assertFalse(esp.deposito_vigente(0,100,100,-1))

    def test_cancelacion_registrada_en_misma_entrega(self):
        from monitor_firebase import Monitor, SEGURO, PAQUETE
        m=Monitor()
        m.mensaje(SEGURO,'ABIERTA',ahora=100)
        m.mensaje(PAQUETE,'DEPOSITO_DETECTADO',ahora=101)
        ident=m.cola[-1][1]
        m.mensaje(PAQUETE,'BLOQUEO_CANCELADO_PESO',ahora=110)
        _,i,d=m.cola[-1]
        self.assertEqual(i,ident)
        self.assertEqual(d['estado'],'BLOQUEO_CANCELADO')
        self.assertEqual(d['motivo_cancelacion'],'PESO_NO_CONFIRMADO')
        self.assertFalse(d['cierre_fisico_verificado'])
        m.mensaje(SEGURO,'CERRADA',ahora=120)
        self.assertEqual(m.cola[-1][1],ident)
        self.assertEqual(m.cola[-1][2]['estado'],'BLOQUEO_ORDENADO')

    def test_cancelacion_sin_entrega_no_crea_registro(self):
        from monitor_firebase import Monitor, PAQUETE
        m=Monitor()
        m.mensaje(PAQUETE,'BLOQUEO_CANCELADO_PESO',ahora=100)
        self.assertFalse(m.cola)

    def test_cancelacion_en_actividad(self):
        from actividad import resumen_actividad
        r=resumen_actividad({'datos':[]},{'datos':[{
            'estado':'BLOQUEO_CANCELADO','fecha_pc':'2026-12-02T12:00:00Z',
            'fecha_cancelacion_pc':'2026-12-02T12:00:05Z','motivo_cancelacion':'PESO_NO_CONFIRMADO'}]})
        self.assertEqual(r['eventos'][0]['tipo'],'Cancelación de bloqueo')
        self.assertEqual(r['eventos'][0]['estado'],'PESO_NO_CONFIRMADO')

    def test_pase_caducado(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'pases.sqlite3'
            p,_=crear_pase_v50(1,db,100)
            self.assertEqual(evaluar_v50([p],False,db,160),'CADUCADO')

if __name__=='__main__':
    unittest.main()
