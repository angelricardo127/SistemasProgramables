# ===========================================================================
# Proyecto: OmniDock - Alcancia Inteligente
# Archivo:  zona_movil.ps1
# Objetivo: Encender la zona con cobertura inalambrica movil de Windows (si esta apagada).
# Equipo:   Israel Dominguez Zendejas (23240380),
#           Jesus Fernandez Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ===========================================================================
# El nombre, la clave y la banda (2.4 GHz) se configuran una vez en Windows:
# Configuracion > Red e Internet > Zona con cobertura inalambrica movil.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, [Type]$tipo) {
    $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result
}
$perfil = [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]::GetInternetConnectionProfile()
if (-not $perfil) {
    $perfil = [Windows.Networking.Connectivity.NetworkInformation]::GetConnectionProfiles() | Select-Object -First 1
}
$tm = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]::CreateFromConnectionProfile($perfil)
if ($tm.TetheringOperationalState -eq 1) {
    Write-Host "La zona movil ya esta encendida."
} else {
    $r = Esperar ($tm.StartTetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult])
    Write-Host "Encendiendo zona movil:" $r.Status
}
