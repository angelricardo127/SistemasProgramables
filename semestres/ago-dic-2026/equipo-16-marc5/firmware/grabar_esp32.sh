#!/usr/bin/env bash
set -euo pipefail

firmware="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
workspace="$(cd -- "$firmware/../../.." && pwd -P)"
port="${1:-/dev/ttyACM0}"
image="$firmware/esp32/marc5_esp32_completo.bin"

if [[ ! -c "$port" ]]; then
    printf 'No se encuentra el puerto de la ESP32 en %s\n' "$port" >&2
    exit 2
fi
if [[ ! -s "$image" ]]; then
    echo 'Falta marc5_esp32_completo.bin. Revisa la extracción del ZIP.' >&2
    exit 2
fi
(cd -- "$firmware/esp32" && sha256sum --check SHA256SUMS.txt)

environment="$workspace/.venv-esp32"
if [[ ! -x "$environment/bin/python" ]]; then
    python3 -m venv "$environment"
fi
python_tool="$environment/bin/python"
if ! "$python_tool" -c 'from importlib.metadata import version; assert version("esptool") == "4.13.0"' 2>/dev/null; then
    "$python_tool" -m pip install 'esptool==4.13.0'
fi

backup_dir="$(mktemp -d "$workspace/respaldo_esp32.XXXXXXXX")"
flash=("$python_tool" -m esptool --chip esp32 --port "$port" --baud 460800)
echo 'Guardando una copia completa de la flash.'
"${flash[@]}" read_flash 0 ALL "$backup_dir/flash_anterior.bin"
test -s "$backup_dir/flash_anterior.bin"
(cd -- "$backup_dir" && sha256sum flash_anterior.bin > SHA256SUMS.txt)
printf 'Respaldo guardado en %s\n' "$backup_dir"
"${flash[@]}" write_flash 0x0 "$image"
