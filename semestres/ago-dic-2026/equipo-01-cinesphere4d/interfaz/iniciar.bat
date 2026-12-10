@echo off
rem ============================================
rem Proyecto:  cineSphere4D
rem Archivo:   interfaz\iniciar.bat
rem Objetivo:  Abrir la interfaz de CineSphere (revisa antes que este todo instalado)
rem Equipo:    Equipo 01
rem            - Aguirre Garcia Gabriel Enrique - 23240414
rem            - Becerra Godinez Cristofer Haret - 23240370
rem            - Ramos Lopez Hector Daniel - 23240423
rem Materia:   Sistemas Programables - ISC TecNM Leon
rem Semestre:  ago-dic-2026
rem ============================================
rem
rem La interfaz abre sola la IA (servidor\ia) cuando se usa "Probar camara" o un bloque "IA automatica".

setlocal EnableExtensions
cd /d "%~dp0"

call "%~dp0instalar.bat" /revisar /nopausa
if errorlevel 1 (
    echo Falta instalar algo: corre interfaz\instalar.bat
    pause
    exit /b 1
)

echo Abriendo la interfaz...
pushd "%~dp0"
call .\mvnw.cmd -q javafx:run
popd
endlocal
