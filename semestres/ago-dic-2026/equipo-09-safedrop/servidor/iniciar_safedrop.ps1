# Proyecto: SafeDrop IA | Equipo 09
# Objetivo: Coordinar los procesos del servidor y la interfaz.
# Integrantes: Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables | ISC TecNM Leon | ago-dic-2026

# SafeDrop IA | Windows PowerShell 5.1
[CmdletBinding()]
param(
    [string]$CamaraIP,
    [string]$Credenciales = (Join-Path $env:USERPROFILE 'SafeDrop_privado\firebase_key.json'),
    [switch]$SinDiagnostico,
    [switch]$SinNavegador,
    [switch]$Rapido,
    [switch]$Integrado,
    [ValidateSet('monitor','captura','sincronizacion','dashboard')]
    [string]$Proceso,
    [string]$Sesion
)
$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
$python = Join-Path $base '.venv_ia\Scripts\python.exe'
Set-Location -LiteralPath $base

if ($Proceso) {
    $Host.UI.RawUI.WindowTitle = "SafeDrop - $Proceso"
    if ($env:SAFEDROP_V42_INICIO -ne $Sesion -or $Sesion -notmatch '^\d{8}T\d{6}_[0-9a-f]{6}$') {
        throw 'Inicia mediante INICIAR_SAFEDROP.cmd.'
    }
    switch ($Proceso) {
        'monitor' { & $python -u '.\monitor_firebase.py' }
        'captura' {
            $tam = if ($Rapido) { 416 } else { 640 }
            $modo = if ($Integrado) { '--qr-v50' } else { '--qr-v42' }
            & $python -u '.\mqtt_bridge.py' --camara $CamaraIP $modo --continuo --sesion $Sesion --imgsz $tam
        }
        'sincronizacion' { & $python -u '.\evidencias_firebase.py' subir --sesion $Sesion --consentimiento }
        'dashboard' {
            $opciones = @(if ($Integrado) { '--pases-v50' } else { '--pases-v42' })
            if (-not $SinDiagnostico) { $opciones += '--diagnostico-local' }
            & $python -u '..\interfaz\dashboard.py' @opciones
        }
    }
    Write-Host "Proceso terminado (codigo $LASTEXITCODE). Cierra esta ventana." -ForegroundColor Yellow
    return
}
function Test-Puerto([string]$Direccion, [int]$Puerto) {
    $tcp = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $tcp.BeginConnect($Direccion, $Puerto, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(1500)) { return $false }
        $tcp.EndConnect($async)
        return $true
    } catch { return $false } finally { $tcp.Close() }
}
$mutex = New-Object System.Threading.Mutex($false, 'Local\SafeDropInicioEquipo09')
$tomado = $false
$ventanas = @()
try {
    try { $tomado = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $tomado = $true }
    if (-not $tomado) { throw 'Ya hay otro arranque de SafeDrop en curso.' }
    Write-Host '=== SAFEDROP IA | EQUIPO 09 ===' -ForegroundColor Cyan
    if (-not $CamaraIP) { $CamaraIP = (Read-Host 'IP actual de la ESP32-S3 CAM').Trim() }
    $ip = $null
    if ($CamaraIP -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or
        -not [Net.IPAddress]::TryParse($CamaraIP,[ref]$ip) -or
        $ip.ToString() -ne $CamaraIP -or [Net.IPAddress]::IsLoopback($ip) -or $CamaraIP -eq '0.0.0.0') {
        throw 'Introduce una IPv4 valida de la camara.'
    }
    $patron = '(?i)(?:^|[\\/\s"])(?:monitor_firebase(?:_v\d+)?|servidor_safedrop_ia|mqtt_bridge|servidor_ia_qr|puente_camara_http|dashboard_safedrop(?:_v\d+)?|dashboard|prueba_visitas_v4|evidencias_firebase(?:_v\d+)?)[.]py(?:[\s"]|$)'
    $existentes = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='py.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine -match $patron })
    if ($existentes.Count -gt 0) {
        $existentes | Select-Object ProcessId,Name,CommandLine | Format-Table -Wrap | Out-Host
        throw 'Ya hay programas SafeDrop activos. Detenlos con Ctrl+C en sus ventanas.'
    }
    foreach ($puerto in @(8080,8081,8082,8083,8084)) {
        if (Test-Puerto '127.0.0.1' $puerto) { throw "Puerto $puerto ocupado. Cierra el servicio anterior." }
    }
    foreach ($archivo in @('.venv_ia\Scripts\python.exe','monitor_firebase.py',
            'mqtt_bridge.py','ia\captura_visitas.py','evidencias_firebase.py','qr_ensayo.py','qr_autorizacion_http.py','qr_validacion.py','vista_qr.py','historial.py','rendimiento.py','actividad.py','autorizacion_qr.py','control_servo.py',
            '..\interfaz\dashboard.py','..\interfaz\dashboard_base.py','yolo11n.pt')) {
        if (-not (Test-Path -LiteralPath (Join-Path $base $archivo) -PathType Leaf)) { throw "Falta $archivo" }
    }
    if (-not (Test-Path -LiteralPath $Credenciales -PathType Leaf)) { throw 'No se encontro firebase_key.json en SafeDrop_privado.' }
    $Credenciales = (Resolve-Path -LiteralPath $Credenciales).Path
    if ((Get-Content -LiteralPath $Credenciales -Raw | ConvertFrom-Json).project_id -ne 'safedrop-19a51') {
        throw 'Las credenciales no pertenecen al proyecto safedrop-19a51.'
    }
    $env:GOOGLE_APPLICATION_CREDENTIALS = $Credenciales
    $env:SAFEDROP_BROKER_IP = '127.0.0.1'
    $env:SAFEDROP_CAMARA_IP = $CamaraIP
    $env:PYTHONUNBUFFERED = '1'
    & $python -c "import cv2, numpy, requests, qrcode, firebase_admin; import paho.mqtt.client as m; from pyzbar.pyzbar import decode; from ultralytics import YOLO; from qr_validacion import evaluar_v42; assert hasattr(m,'CallbackAPIVersion'); print('Dependencias OK')"
    if ($LASTEXITCODE -ne 0) { throw 'Revisa las dependencias del entorno .venv_ia.' }
    if (-not (Test-Puerto '127.0.0.1' 1883)) {
        $servicio = Get-Service -Name mosquitto -ErrorAction SilentlyContinue
        if ($servicio -and $servicio.Status -ne 'Running') {
            try { Start-Service mosquitto; (Get-Service mosquitto).WaitForStatus('Running',[TimeSpan]::FromSeconds(10)) }
            catch { throw 'Inicia Mosquitto como administrador o con tu configuracion local autorizada.' }
        }
    }
    if (-not (Test-Puerto '127.0.0.1' 1883)) { throw 'MQTT local no responde en el puerto 1883.' }
    if (-not (Test-Puerto $CamaraIP 80)) { throw ('Camara no responde en {0}:80. Verifica IP y conexion.' -f $CamaraIP) }
    Write-Host '[OK] Credenciales, dependencias y puertos.' -ForegroundColor Green
    $env:SAFEDROP_V50 = 'NO'
    if ($Integrado) {
        & $python -c "from control_servo import cargar_clave; cargar_clave(); print('Clave local disponible')"
        if ($LASTEXITCODE -ne 0) { throw 'Configura la clave privada primero.' }
        Write-Host 'MODO INTEGRADO: el servo puede moverse. Solo red privada de prueba y supervision presencial. Puerta cerrada, plataforma vacia, manos fuera del mecanismo.' -ForegroundColor Yellow
        if ((Read-Host 'Confirma consentimiento, firmware definitivo, red privada y supervision (escribe INTEGRAR)') -ne 'INTEGRAR') { throw 'Arranque cancelado.' }
        $env:SAFEDROP_V50 = 'SI'
    } else {
        Write-Host 'Modo de validacion sin apertura. Plataforma vacia durante tara. Solo capturas consentidas.' -ForegroundColor Yellow
        if ((Read-Host 'Confirma consentimiento y servo desconectado (SI/NO)') -ne 'SI') { throw 'Arranque cancelado.' }
    }
    $Sesion = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0,6)
    $env:SAFEDROP_V42_INICIO = $Sesion
    $env:SAFEDROP_VISTA_TOKEN = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $carpeta = Join-Path (Join-Path $base 'resultados_visitas_v4_local') $Sesion
    if (Test-Path -LiteralPath $carpeta) { throw 'La sesion ya existe; reintenta.' }
    $shell = Join-Path $PSHOME 'powershell.exe'
    Write-Host "SESION: $Sesion"
    foreach ($nombre in @('monitor','captura','sincronizacion','dashboard')) {
        if ($nombre -eq 'sincronizacion') {
            for ($i=0; $i -lt 60 -and -not (Test-Path -LiteralPath $carpeta -PathType Container); $i++) {
                Start-Sleep -Seconds 1
            }
            if (-not (Test-Path -LiteralPath $carpeta -PathType Container)) { throw 'Captura no creo la sesion. Revisa su ventana.' }
        }
        $argsWorker = '-NoProfile -NoExit -ExecutionPolicy Bypass -File "{0}" -Proceso {1} -CamaraIP {2} -Sesion {3}' -f $PSCommandPath,$nombre,$CamaraIP,$Sesion
        if ($SinDiagnostico) { $argsWorker += ' -SinDiagnostico' }
        if ($Rapido) { $argsWorker += ' -Rapido' }
        if ($Integrado) { $argsWorker += ' -Integrado' }
        $ventanas += Start-Process -FilePath $shell -ArgumentList $argsWorker -WorkingDirectory $base -PassThru
        Write-Host "[INICIADO] $nombre (consulta su ventana)"
    }
    $revisionEsperada = if ($Integrado) { '5.0' } else { '4.5' }
    $modoEsperado = if ($Integrado) { 'V50' } else { 'V42' }
    $listo = $false
    for ($i=0; $i -lt 25; $i++) {
        try {
            $salud = Invoke-RestMethod -Uri 'http://127.0.0.1:8083/api/salud' -TimeoutSec 2
            if ($salud.version -eq '4.2' -and $salud.revision -eq $revisionEsperada -and $salud.modo_qr -eq $modoEsperado -and $salud.pases -eq $true) { $listo = $true; break }
        } catch { }
        Start-Sleep -Seconds 1
    }
    if (-not $listo) { throw 'No se confirmo el dashboard esperado. Revisa las cuatro ventanas.' }
    Write-Host "[OK] Dashboard SafeDrop: http://127.0.0.1:8083/" -ForegroundColor Green
    if (-not $SinNavegador) { Start-Process 'http://127.0.0.1:8083/' }
    Write-Host 'Comprueba MQTT conectado, Firebase OK y datos recientes. Un puerto abierto no confirma la captura.'
    Write-Host 'Para detener: Ctrl+C en las cuatro ventanas y luego cierralas.'
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    if ($ventanas.Count -gt 0) { Write-Warning 'Algunos servicios pudieron iniciarse. Detenlos con Ctrl+C antes de reintentar.' }
    exit 1
} finally {
    if ($tomado) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
