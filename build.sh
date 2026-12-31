#!/usr/bin/env bash
# M0: única reconstrucción autorizada hasta que exista un hook verificado.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
MODE="${1:-base}"

if [[ -z "${CLEAN_ROM:-}" ]]; then
    if [[ -f "rom/in/base.gba" ]]; then
        CLEAN_ROM="rom/in/base.gba"
    elif [[ -f "rom/Mega Man Zero 3 (USA).gba" ]]; then
        CLEAN_ROM="rom/Mega Man Zero 3 (USA).gba"
    else
        CLEAN_ROM="Mega Man Zero 3 (USA).gba"
    fi
fi
if [[ -z "${EX_PATCH:-}" ]]; then
    if [[ -f "rom/in/mmz3ex.ips" ]]; then
        EX_PATCH="rom/in/mmz3ex.ips"
    elif [[ -f "rom/in/z3-ex.ips" ]]; then
        EX_PATCH="rom/in/z3-ex.ips"
    else
        EX_PATCH="z3-ex.ips"
    fi
fi
OUTPUT="${OUTPUT:-rom/base-ex.gba}"

case "$MODE" in
    base)
        "$PYTHON" tools/verify_base.py \
            --rom "$CLEAN_ROM" \
            --patch "$EX_PATCH" \
            --base-sha1 base.sha1 \
            --patch-sha1 patch.sha1 \
            --output "$OUTPUT"
        ;;
    verify)
        "$PYTHON" tools/verify_base.py \
            --rom "$CLEAN_ROM" \
            --patch "$EX_PATCH" \
            --base-sha1 base.sha1 \
            --patch-sha1 patch.sha1 \
            --no-write
        ;;
    *)
        echo "Solo M0/base está habilitado. No hay hooks ni ensamblador verificados." >&2
        echo "Usa ./build.sh (reconstruye) o ./build.sh verify (solo comprueba)." >&2
        exit 2
        ;;
esac
