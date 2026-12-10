@echo off
rem ===========================================================================
rem Proyecto: OmniDock - Alcancia Inteligente
rem Archivo:  INICIAR_OMNIDOCK.bat
rem Objetivo: Doble clic para encender zona movil, servidor y dashboard.
rem Equipo:   Israel Dominguez Zendejas (23240380),
rem           Jesus Fernandez Olmos (23240357),
rem           Emilio Uriel Rocha Manzano (23240356)
rem Materia:  Sistemas Programables - ISC TecNM Leon
rem Semestre: ago-dic-2026
rem ===========================================================================
title OmniDock - Servidor
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0servidor\iniciar.ps1" %*
echo.
echo El servidor se detuvo.
pause
