@echo off
rem ============================================
rem Proyecto:  cineSphere4D
rem Archivo:   interfaz\instalar.bat
rem Objetivo:  Revisar e instalar todo lo que necesita la PC para correr CineSphere (Java, Python, librerias, modelos)
rem Equipo:    Equipo 01
rem            - Aguirre Garcia Gabriel Enrique - 23240414
rem            - Becerra Godinez Cristofer Haret - 23240370
rem            - Ramos Lopez Hector Daniel - 23240423
rem Materia:   Sistemas Programables - ISC TecNM Leon
rem Semestre:  ago-dic-2026
rem ============================================
rem
rem Uso (doble clic, o desde cualquier carpeta; esta en interfaz\):
rem     instalar.bat            revisa todo e instala lo que falte
rem     instalar.bat /revisar   solo revisa, no instala nada
rem     instalar.bat /nopausa   no espera una tecla al terminar (lo usa iniciar.bat)
rem
rem Que revisa / instala:
rem   1. JDK 25 o mas nuevo            (winget: EclipseAdoptium.Temurin.25.JDK)
rem   2. Python 3.10 o mas nuevo       (winget: Python.Python.3.13)
rem   3. Entorno virtual de la IA      en %LOCALAPPDATA%\CineSphere\venv (fuera del repositorio, ~1 GB)
rem   4. Librerias de servidor\requirements.txt dentro de ese entorno
rem   5. Modelos de la IA              CLIP (~600 MB) y YuNet (rostros)
rem   6. Librerias de la interfaz      JavaFX, Firebase, etc. con Maven (mvnw de esta carpeta)
rem   7. Configuracion de Firebase     firebase\config_local.json (opcional, solo avisa)

setlocal EnableExtensions
rem Este archivo vive en interfaz\; la raiz del proyecto es la carpeta de arriba
set "INTERFAZ=%~dp0"
for %%I in ("%~dp0..") do set "RAIZ=%%~fI"
cd /d "%RAIZ%"

set "SOLO_REVISAR="
set "NO_PAUSA="
for %%A in (%*) do (
    if /i "%%~A"=="/revisar" set "SOLO_REVISAR=1"
    if /i "%%~A"=="/nopausa" set "NO_PAUSA=1"
)

set "VENV=%LOCALAPPDATA%\CineSphere\venv"
if defined CINESPHERE_VENV set "VENV=%CINESPHERE_VENV%"
set "PY=%VENV%\Scripts\python.exe"
set "FALTAN=0"
set "AVISOS=0"

echo.
echo  ==========================================================
echo   CineSphere 4D - revision de dependencias
if defined SOLO_REVISAR (echo   Modo: solo revisar) else (echo   Modo: revisar e instalar lo que falte)
echo  ==========================================================

set "WINGET="
where winget >nul 2>&1 && set "WINGET=1"

rem ---------------------------------------------------------------- 1. Java
echo.
echo [1/7] Java JDK 25 o mas nuevo
call :buscar_java
if not defined JAVA_OK if not defined SOLO_REVISAR (
    if defined WINGET (
        echo   No se encontro. Instalando Eclipse Temurin JDK 25 con winget...
        winget install --id EclipseAdoptium.Temurin.25.JDK -e --silent --accept-package-agreements --accept-source-agreements
        call :buscar_java
    ) else (
        echo   winget no esta disponible: descarga el JDK 25 de https://adoptium.net
    )
)
if defined JAVA_OK (
    echo   [OK]    JDK en %JAVA_HOME%
) else (
    echo   [FALTA] JDK 25. Instalalo de https://adoptium.net y vuelve a correr este archivo
    set /a FALTAN+=1
)

rem ---------------------------------------------------------------- 2. Python
echo.
echo [2/7] Python 3.10 o mas nuevo
if exist "%PY%" (
    echo   [OK]    el entorno de la IA ya existe, usa su propio Python
    goto :venv
)
call :buscar_python
if not defined BASEPY if not defined SOLO_REVISAR (
    if defined WINGET (
        echo   No se encontro. Instalando Python 3.13 con winget...
        winget install --id Python.Python.3.13 -e --silent --accept-package-agreements --accept-source-agreements
        call :buscar_python
    ) else (
        echo   winget no esta disponible: descarga Python de https://www.python.org/downloads/
    )
)
if defined BASEPY (
    echo   [OK]    %BASEPY%
) else (
    echo   [FALTA] Python 3. Instalalo de https://www.python.org/downloads/ y vuelve a correr este archivo
    set /a FALTAN+=1
)

rem ---------------------------------------------------------------- 3. Entorno virtual
:venv
echo.
echo [3/7] Entorno virtual de la IA: %VENV%
if not exist "%PY%" if defined BASEPY if not defined SOLO_REVISAR (
    echo   Creando el entorno...
    "%BASEPY%" -m venv "%VENV%"
)
if exist "%PY%" (
    echo   [OK]    entorno listo
) else (
    echo   [FALTA] entorno virtual
    set /a FALTAN+=1
    goto :interfaz
)

rem ---------------------------------------------------------------- 4. Librerias de Python
echo.
echo [4/7] Librerias de Python (servidor\requirements.txt)
"%PY%" servidor\verificar_dependencias.py
if errorlevel 1 if not defined SOLO_REVISAR (
    echo   Instalando las que faltan (torch y OpenCV pesan; puede tardar varios minutos^)...
    "%PY%" -m pip install --upgrade pip
    "%PY%" -m pip install -r servidor\requirements.txt
    "%PY%" servidor\verificar_dependencias.py
)
"%PY%" servidor\verificar_dependencias.py >nul 2>&1
if errorlevel 1 (
    set /a FALTAN+=1
    goto :interfaz
)

rem ---------------------------------------------------------------- 5. Modelos de la IA
echo.
echo [5/7] Modelos de la IA
set "DESCARGAR=--descargar"
if defined SOLO_REVISAR set "DESCARGAR="
"%PY%" servidor\verificar_dependencias.py --solo-modelos %DESCARGAR%
if errorlevel 1 (
    echo   [AVISO] faltan modelos: la IA los descarga sola la primera vez que se abre ^(con internet^)
    set /a AVISOS+=1
)

rem ---------------------------------------------------------------- 6. Interfaz (Maven)
:interfaz
echo.
echo [6/7] Librerias de la interfaz JavaFX (Maven)
if not defined JAVA_OK (
    echo   [FALTA] se necesita el JDK para revisar la interfaz
    set /a FALTAN+=1
    goto :firebase
)
pushd "%INTERFAZ%"
call .\mvnw.cmd -q -o compile >nul 2>&1
if errorlevel 1 if not defined SOLO_REVISAR (
    echo   Descargando Maven y las librerias de la interfaz ^(la primera vez tarda^)...
    call .\mvnw.cmd -q compile
)
call .\mvnw.cmd -q -o compile >nul 2>&1
if errorlevel 1 (
    echo   [FALTA] librerias de la interfaz ^(corre este archivo con internet^)
    set /a FALTAN+=1
) else (
    echo   [OK]    la interfaz compila
)
popd

rem ---------------------------------------------------------------- 7. Firebase
:firebase
echo.
echo [7/7] Configuracion de Firebase (opcional)
if exist "firebase\config_local.json" (
    echo   [OK]    firebase\config_local.json
) else (
    echo   [AVISO] sin firebase\config_local.json: todo funciona, pero sin guardar en la nube.
    echo           Ver docs\firebase_guia.md ^(copia firebase\config_ejemplo.json y pon tu llave^)
    set /a AVISOS+=1
)

rem ---------------------------------------------------------------- resumen
echo.
echo  ==========================================================
if "%FALTAN%"=="0" (
    echo   TODO LISTO. Para abrir el programa: interfaz\iniciar.bat
) else (
    echo   Faltan %FALTAN% cosa^(s^). Revisa los [FALTA] de arriba.
    if defined SOLO_REVISAR echo   Corre interfaz\instalar.bat sin /revisar para instalarlas.
)
if not "%AVISOS%"=="0" echo   Avisos: %AVISOS% ^(no impiden usar el programa^)
echo  ==========================================================
echo.
if not defined NO_PAUSA pause
endlocal & set "JAVA_HOME=%JAVA_HOME%" & exit /b %FALTAN%


rem ================================================================ subrutinas

:buscar_java
rem Busca un JDK 25+ (con javac) y deja JAVA_HOME apuntando a el; JAVA_OK=1 si lo encontro
set "JAVA_OK="
if defined JAVA_HOME call :probar_java "%JAVA_HOME%"
if defined JAVA_OK exit /b 0
for /f "delims=" %%J in ('where javac 2^>nul') do if not defined JAVA_OK call :probar_java "%%~dpJ.."
if defined JAVA_OK exit /b 0
for /d %%D in ("%ProgramFiles%\Eclipse Adoptium\jdk-*" "%ProgramFiles%\Java\jdk-*" "%ProgramFiles%\Microsoft\jdk-*" "%USERPROFILE%\.jdks\*") do (
    if not defined JAVA_OK call :probar_java "%%~fD"
)
exit /b 0

:probar_java
if not exist "%~1\bin\javac.exe" exit /b 1
"%~1\bin\java.exe" -version 2>&1 | findstr /r /c:"version .2[5-9]" /c:"version .[3-9][0-9]" >nul || exit /b 1
for %%P in ("%~1") do set "JAVA_HOME=%%~fP"
set "JAVA_OK=1"
exit /b 0

:buscar_python
rem Busca un Python 3.10+ (no el acceso directo de la Microsoft Store) y deja su ruta en BASEPY
set "BASEPY="
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2^>nul') do set "BASEPY=%%P"
if defined BASEPY exit /b 0
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do (
    if exist "%%~fD\python.exe" set "BASEPY=%%~fD\python.exe"
)
exit /b 0
