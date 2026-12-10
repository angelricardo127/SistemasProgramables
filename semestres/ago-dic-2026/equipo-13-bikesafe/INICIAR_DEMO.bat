@echo off
REM ============================================
REM Proyecto:  BikeSafe - Sistema de vigilancia y alarma para bicicletas
REM Archivo:   INICIAR_DEMO.bat
REM Objetivo:  Con doble clic: instala lo necesario, arranca el servidor
REM            (IA + Firebase) y abre el dashboard en el navegador
REM Equipo:    Oscar Sandoval Cabrera (23240457),
REM            Diego Josue Talamantes Santiago (23240355)
REM Materia:   Sistemas Programables - ISC TecNM Leon
REM Semestre:  ago-dic-2026
REM ============================================
chcp 65001 >nul
cd /d "%~dp0"
title BikeSafe - preparando

REM ---- 1. Buscar Python (primero el que trae Thonny) ----
set "PY="
if exist "%LOCALAPPDATA%\Programs\Thonny\python.exe" set "PY=%LOCALAPPDATA%\Programs\Thonny\python.exe"
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo No encontre Python. Instala Thonny o Python 3 y vuelve a intentar.
    pause
    exit /b 1
)
echo Python: %PY%

REM ---- 2. Revisar las llaves (vienen en el zip, no estan en GitHub) ----
if not exist "servidor\serviceAccountKey.json" (
    echo FALTA servidor\serviceAccountKey.json  ^(copialo de CONFIGS_REALES^)
    pause
    exit /b 1
)
if not exist "servidor\clave_mqtt.txt" (
    echo FALTA servidor\clave_mqtt.txt  ^(copialo de CONFIGS_REALES^)
    pause
    exit /b 1
)

REM ---- 3. Instalar librerias (la primera vez tarda 2-5 min) ----
echo.
echo Instalando librerias (solo tarda la primera vez)...
"%PY%" -m pip install --user --disable-pip-version-check -q -r servidor\requirements.txt
if errorlevel 1 (
    echo.
    echo No se pudieron instalar las librerias. Revisa el internet y vuelve a intentar.
    pause
    exit /b 1
)

REM ---- 4. Arrancar el servidor y el dashboard (dos ventanas) ----
start "BikeSafe SERVIDOR (no cerrar)" /D "%~dp0servidor" cmd /k ""%PY%" mqtt_bridge.py"
start "BikeSafe DASHBOARD (no cerrar)" /D "%~dp0interfaz" cmd /k ""%PY%" -m http.server 8000"

REM ---- 5. Abrir el navegador ----
timeout /t 4 >nul
start "" http://localhost:8000
echo.
echo Listo. Dejen abiertas las dos ventanas negras mientras usan el dashboard.
echo Para apagar: cierren esas dos ventanas.
timeout /t 8 >nul
