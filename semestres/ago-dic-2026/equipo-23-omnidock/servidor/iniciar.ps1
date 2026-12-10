# ===========================================================================
# Proyecto: OmniDock - Alcancia Inteligente
# Archivo:  iniciar.ps1
# Objetivo: Encender la zona movil, encontrar la camara y arrancar servidor y dashboard.
# Equipo:   Israel Dominguez Zendejas (23240380),
#           Jesus Fernandez Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ===========================================================================
# Uso (desde la carpeta servidor):   powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
# Sin Firebase (sin internet):       ... .\iniciar.ps1 -SinFirebase
# Solo ver la IP de la camara:       ... .\iniciar.ps1 -SoloBuscar
param([switch]$SinFirebase, [switch]$SoloBuscar)

$mosq = Get-Service -Name mosquitto -ErrorAction SilentlyContinue
if (-not $mosq) {
    Write-Host "No esta instalado Mosquitto (ver servidor/mosquitto/LEEME.md)." -ForegroundColor Red
} elseif ($mosq.Status -ne 'Running') {
    try { Start-Service mosquitto -ErrorAction Stop; Write-Host "Mosquitto encendido." }
    catch { Write-Host "Mosquitto esta apagado. Abre PowerShell como administrador y corre: Start-Service mosquitto" -ForegroundColor Red }
}

# Enciende la zona movil de Windows si se apago (su nombre y clave van en firmware/config.py).
& (Join-Path $PSScriptRoot "zona_movil.ps1")

function Probar-Camara($ip) {
    # Basta el encabezado X-Formato: llega aunque el Wi-Fi este lento y la foto tarde.
    $cab = & curl.exe -s -m 3 -D - -o NUL "http://$ip/capture" 2>$null
    return [bool]($cab -match 'X-Formato')
}

# 1) Lo mas rapido: la zona movil anota cada equipo conectado; se prueba solo a esos.
#    Se repite hasta 40 s, lo que tardan las placas en conectarse despues de prenderlas.
Write-Host "Buscando la camara en la zona movil (hasta 40 s)..."
$ip = $null
$limite = (Get-Date).AddSeconds(40)
while (-not $ip -and (Get-Date) -lt $limite) {
    $vecinos = Get-NetNeighbor -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -match '^192\.168\.137\.' -and $_.IPAddress -notmatch '\.(1|255)$' -and
                       $_.State -ne 'Unreachable' -and $_.LinkLayerAddress -and
                       $_.LinkLayerAddress -notin @('ff-ff-ff-ff-ff-ff', '00-00-00-00-00-00') } |
        ForEach-Object { $_.IPAddress }
    foreach ($v in $vecinos) {
        if (Probar-Camara $v) { $ip = $v; break }
    }
    if (-not $ip) { Start-Sleep -Seconds 3 }
}

# Redes donde puede estar: la zona movil (192.168.137.x) y la red Wi-Fi de la laptop.
$redes = Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred |
    Where-Object { $_.IPAddress -match '^192\.168\.' -and $_.IPAddress -notmatch '^192\.168\.56\.' } |
    ForEach-Object { ($_.IPAddress -split '\.')[0..2] -join '.' } | Select-Object -Unique
Write-Host ("Laptop en: " + (($redes | ForEach-Object { "$_.x" }) -join ", "))

function Buscar-Camara($red) {
    # 1) equipos con pagina web (puerto 80)  2) el que entregue una foto completa
    $tareas = foreach ($i in 2..254) {
        $c = New-Object System.Net.Sockets.TcpClient
        [pscustomobject]@{ ip = "$red.$i"; cli = $c; t = $c.ConnectAsync("$red.$i", 80) }
    }
    Start-Sleep -Milliseconds 2500
    $abiertos = $tareas | Where-Object { $_.t.Status -eq "RanToCompletion" -and $_.cli.Connected } | ForEach-Object { $_.ip }
    $tareas | ForEach-Object { $_.cli.Close() }
    foreach ($ip in ($abiertos | Select-Object -First 8)) {
        if (Probar-Camara $ip) { return $ip }
    }
    return $null
}

# 2) Si no aparece, se busca en cada red.
if (-not $ip) {
    foreach ($r in $redes) {
        Write-Host "Buscando la camara en $r.x ..."
        $ip = Buscar-Camara $r
        if ($ip) { break }
    }
}

if ($ip) {
    Write-Host "Camara encontrada en $ip" -ForegroundColor Green
    $env:OMNIDOCK_IP_CAM = $ip
} else {
    Write-Host "No encontre la camara. Revisa que este encendida y en la misma red que la laptop." -ForegroundColor Yellow
    Write-Host "El servidor arranca igual; los billetes se devolveran hasta que aparezca."
}
if ($SoloBuscar) { return }

# Un servidor viejo abierto publicaria otro saldo encima del bueno: se cierra antes de arrancar.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'mqtt_bridge\.py' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Servidor anterior cerrado (PID $($_.ProcessId))." }
if ($SinFirebase) { $env:OMNIDOCK_SIN_FIREBASE = "1" } else { Remove-Item Env:OMNIDOCK_SIN_FIREBASE -ErrorAction SilentlyContinue }

if (-not (Test-Path (Join-Path $PSScriptRoot "credenciales_firebase.json")) -and -not $SinFirebase) {
    Write-Host "Falta servidor/credenciales_firebase.json: el saldo solo se guarda local." -ForegroundColor Yellow
}

Start-Process (Join-Path $PSScriptRoot "..\interfaz\index.html")
Write-Host "Servidor corriendo. Para apagarlo: Ctrl+C." -ForegroundColor Green
python -u (Join-Path $PSScriptRoot "mqtt_bridge.py")
