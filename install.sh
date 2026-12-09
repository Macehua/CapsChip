#!/usr/bin/env bash
# Instalador de CapsChip.
#
#   ./install.sh              instala y arranca el indicador
#   ./install.sh --uninstall  lo desinstala
#
set -euo pipefail

APP="capschip"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/$APP.py"
DEST_DIR="$HOME/.local/share/$APP"
DEST="$DEST_DIR/$APP.py"
AUTOSTART="$HOME/.config/autostart/$APP.desktop"
# Nombre que systemd le da al autostart (xdg-autostart-generator).
SYSTEMD_UNIT="app-$APP@autostart.service"
PYTHON="$(command -v python3 || true)"

die() { echo "Error: $*" >&2; exit 1; }

have_systemd() {
    command -v systemctl >/dev/null 2>&1 \
        && [ -n "${XDG_RUNTIME_DIR:-}" ] \
        && systemctl --user show-environment >/dev/null 2>&1
}

systemd_unit_exists() {
    have_systemd && systemctl --user cat "$SYSTEMD_UNIT" >/dev/null 2>&1
}

# ¿Hay algún Python ejecutando capschip.py? (sin pkill -f, que también
# mataría a esta misma shell porque su línea de comandos contiene el nombre).
capschip_pids() {
    local proc cmd first
    for proc in /proc/[0-9]*; do
        [ -r "$proc/cmdline" ] || continue
        cmd="$(tr '\0' ' ' < "$proc/cmdline" 2>/dev/null)" || continue
        first="${cmd%% *}"
        case "${first##*/}" in
            python3|python3.*|python) ;;
            *) continue ;;
        esac
        case "$cmd" in
            *"$APP.py"*) echo "${proc#/proc/}" ;;
        esac
    done
}

stop_running() {
    local pids pid alive

    # Si systemd gestiona el autostart, pararlo por ahí: es lo que evita que
    # lo relance mientras el instalador está sustituyendo el programa.
    if systemd_unit_exists; then
        systemctl --user stop "$SYSTEMD_UNIT" 2>/dev/null || true
    fi

    pids="$(capschip_pids)"
    if [ -z "$pids" ]; then
        return 0
    fi

    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        alive=0
        for pid in $pids; do
            [ -d "/proc/$pid" ] && alive=1
        done
        [ "$alive" = 0 ] && return 0
        sleep 0.2
    done
    for pid in $pids; do
        [ -d "/proc/$pid" ] && kill -9 "$pid" 2>/dev/null || true
    done
    sleep 0.2
}

start_wanted() {
    if systemd_unit_exists; then
        systemctl --user daemon-reload >/dev/null 2>&1 || true
        if systemctl --user start "$SYSTEMD_UNIT" 2>/dev/null; then
            return 0
        fi
    fi
    setsid nohup "$PYTHON" "$DEST" >/dev/null 2>&1 < /dev/null &
}

if [ "${1:-}" = "--uninstall" ]; then
    stop_running
    rm -f "$DEST" "$AUTOSTART"
    rmdir "$DEST_DIR" 2>/dev/null || true
    have_systemd && systemctl --user daemon-reload >/dev/null 2>&1 || true
    echo "CapsChip desinstalado."
    exit 0
fi

[ -f "$SRC" ] || die "no encuentro $SRC"
[ -n "$PYTHON" ] || die "python3 no está instalado"

"$PYTHON" - <<'EOF' || die "faltan dependencias: instala python3-gi y gir1.2-gtk-3.0"
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk  # noqa: F401
if Gdk.Display.get_default() is None:
    raise SystemExit("no hay servidor gráfico disponible")
EOF

mkdir -p "$DEST_DIR" "$(dirname "$AUTOSTART")"
install -m 755 "$SRC" "$DEST"

cat > "$AUTOSTART" <<EOF
[Desktop Entry]
Type=Application
Name=CapsChip
Comment=Indicador gráfico de Bloq Mayús
Exec=$PYTHON $DEST
Icon=input-keyboard-symbolic
Terminal=false
StartupNotify=false
Hidden=false
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
Categories=Utility;
EOF

old_pids="$(capschip_pids)"
stop_running
start_wanted
sleep 1

new_pids="$(capschip_pids)"
if [ -z "$new_pids" ] || [ "$new_pids" = "$old_pids" ]; then
    echo "Aviso: CapsChip no quedó en ejecución (¿sigue la instancia vieja?)." >&2
    echo "Arráncalo a mano para ver el error: $PYTHON $DEST" >&2
    exit 1
fi

echo "CapsChip instalado y en ejecución."
echo "  programa:   $DEST"
echo "  autostart:  $AUTOSTART"
echo
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    echo "Sesión Wayland: el aviso se muestra con el OSD nativo de Plasma"
    echo "(sin ventana, sin robar el foco). En X11 se usa el chip de la esquina."
else
    echo "Prueba a pulsar Bloq Mayús. Para el aviso grande: --popup"
fi
