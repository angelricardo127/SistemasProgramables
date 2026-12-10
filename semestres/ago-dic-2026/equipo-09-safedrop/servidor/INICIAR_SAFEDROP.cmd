@echo off
REM Proyecto: SafeDrop IA | Equipo 09
REM Objetivo: Iniciar SafeDrop desde Windows.
REM Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
REM Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026
setlocal
cd /d "%~dp0"
if not "%~1"=="" goto directo
:menu
cls
echo ========================================
echo SAFEDROP IA - PROYECTO FINAL - EQUIPO 09
echo ========================================
echo [1] Iniciar SafeDrop IA (recepcion automatica supervisada)
echo [2] Ejecutar pruebas automatizadas
echo [3] Consultar evidencias locales
echo [0] Salir
choice /c 1230 /n /m "Selecciona una opcion: "
if errorlevel 255 exit /b 1
if errorlevel 4 exit /b 0
if errorlevel 3 goto evidencias
if errorlevel 2 goto pruebas
if errorlevel 1 goto integrado
exit /b 1
:integrado
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_safedrop.ps1" -Integrado
goto fin
:directo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_safedrop.ps1" %*
goto fin
:pruebas
if not exist ".venv_ia\Scripts\python.exe" goto sinpython
".venv_ia\Scripts\python.exe" -m unittest pruebas.test_pases_ensayo pruebas.test_evidencias pruebas.test_dashboard pruebas.test_pases_validacion pruebas.test_vista_qr pruebas.test_historial pruebas.test_rendimiento pruebas.test_actividad pruebas.test_seguro -v
set "RC=%ERRORLEVEL%"
echo Codigo de salida: %RC%
pause
goto menu
:sinpython
echo No se encontro el entorno .venv_ia.
pause
goto menu
:evidencias
if not exist "%USERPROFILE%\SafeDrop_privado\evidencias_qr_local\" goto sinevidencias
explorer "%USERPROFILE%\SafeDrop_privado\evidencias_qr_local"
goto menu
:sinevidencias
echo Aun no hay fotografias de autorizacion guardadas localmente.
pause
goto menu
:fin
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo SafeDrop termino con codigo %RC%.
pause
exit /b %RC%
