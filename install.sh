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
    rm -f "$AUTOSTART"
    rm -rf -- "$DEST_DIR"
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

# gtk-layer-shell permite anclar el aviso a la esquina superior derecha en
# Wayland. Si no está instalado en el sistema, se usa una copia local del
# paquete de la distro: no hace falta root. Si no se puede, CapsChip cae al
# OSD nativo de Plasma.
install_layer_shell() {
    if "$PYTHON" -c 'import gi; gi.require_version("GtkLayerShell","0.1"); from gi.repository import GtkLayerShell' >/dev/null 2>&1; then
        return 0
    fi
    command -v apt-get >/dev/null 2>&1 || return 0
    command -v dpkg-deb >/dev/null 2>&1 || return 0

    local tmp lib libdir girdir deb
    tmp="$(mktemp -d)" || return 0
    if (cd "$tmp" && apt-get download libgtk-layer-shell0 \
            gir1.2-gtklayershell-0.1 >/dev/null 2>&1); then
        rm -rf -- "$DEST_DIR/vendor"
        mkdir -p "$DEST_DIR/vendor"
        for deb in "$tmp"/*.deb; do
            dpkg-deb -x "$deb" "$DEST_DIR/vendor" 2>/dev/null || true
        done
    fi
    rm -rf -- "$tmp"

    lib="$(find "$DEST_DIR/vendor/usr/lib" -maxdepth 2 \
        -name 'libgtk-layer-shell.so.0' -print -quit 2>/dev/null || true)"
    if [ -z "$lib" ]; then
        rm -rf -- "$DEST_DIR/vendor"
        return 0
    fi
    libdir="$(dirname "$lib")"
    girdir="$libdir/girepository-1.0"
    if ! GI_TYPELIB_PATH="$girdir" LD_LIBRARY_PATH="$libdir" "$PYTHON" \
        -c 'import gi; gi.require_version("GtkLayerShell","0.1"); from gi.repository import GtkLayerShell' >/dev/null 2>&1; then
        rm -rf -- "$DEST_DIR/vendor"
    fi
}

install_layer_shell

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
    if [ -d "$DEST_DIR/vendor" ]; then
        echo "Sesión Wayland: aviso anclado arriba a la derecha (gtk-layer-shell"
        echo "local, sin root), sin robar el foco. En X11 se usa el chip."
    else
        echo "Sesión Wayland: sin gtk-layer-shell; se usa el OSD de Plasma."
    fi
else
    echo "Prueba a pulsar Bloq Mayús. Para el aviso grande: --popup"
fi
