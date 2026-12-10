# Pruebas automatizadas

Ejecutar desde servidor/ con las placas desconectadas; no se acciona el servo. Opción 2 del lanzador o:

```powershell
.\.venv_ia\Scripts\python.exe -m unittest pruebas.test_pases_ensayo pruebas.test_evidencias pruebas.test_dashboard pruebas.test_pases_validacion pruebas.test_vista_qr pruebas.test_historial pruebas.test_rendimiento pruebas.test_actividad pruebas.test_seguro -v
```

Se conservaron los 66 casos de la batería principal; los nombres y rutas se reorganizaron. La ejecución exitosa anterior queda documentada en las evidencias del equipo. Repetir la batería después de actualizar.

Prueba adicional (3 casos históricos de la base de autorización que sigue siendo dependencia):
```powershell
.\.venv_ia\Scripts\python.exe -m unittest pruebas.test_base_qr -v
```
