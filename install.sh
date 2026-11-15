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
PYTHON="$(command -v python3 || true)"

die() { echo "Error: $*" >&2; exit 1; }

# Solo mata procesos que sean realmente Python ejecutando capschip.py.
stop_running() {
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
            *"$APP.py"*) kill "${proc#/proc/}" 2>/dev/null || true ;;
        esac
    done
    sleep 0.4
}

if [ "${1:-}" = "--uninstall" ]; then
    stop_running
    rm -f "$DEST" "$AUTOSTART"
    rmdir "$DEST_DIR" 2>/dev/null || true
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
    raise SystemExit("no hay servidor X disponible")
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

stop_running
setsid nohup "$PYTHON" "$DEST" >/dev/null 2>&1 < /dev/null &
sleep 1

echo "CapsChip instalado y en ejecución."
echo "  programa:   $DEST"
echo "  autostart:  $AUTOSTART"
echo
echo "Prueba a pulsar Bloq Mayús. Para el aviso grande: --popup"
