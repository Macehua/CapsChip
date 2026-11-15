#!/usr/bin/env bash
# Detiene cualquier instancia de CapsChip.
#
# No uses `pkill -f capschip`: también mataría esta misma shell, porque su
# línea de comandos contiene ese texto. Aquí se comprueba que el proceso sea
# realmente Python antes de matarlo.
set -u

is_python() {
    local first="${1%% *}"
    case "${first##*/}" in
        python3|python3.*|python) return 0 ;;
        *) return 1 ;;
    esac
}

found=0
for proc in /proc/[0-9]*; do
    pid="${proc#/proc/}"
    [ "$pid" = "$$" ] && continue
    [ -r "$proc/cmdline" ] || continue
    cmd="$(tr '\0' ' ' < "$proc/cmdline" 2>/dev/null)" || true
    is_python "$cmd" || continue
    case "$cmd" in
        *capschip.py*)
            kill "$pid" 2>/dev/null || true
            echo "detenido PID $pid"
            found=1
            ;;
    esac
done

[ "$found" = 0 ] && echo "no había ninguna instancia en ejecución"
sleep 0.4
exit 0
