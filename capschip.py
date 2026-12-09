#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CapsChip — indicador gráfico de Bloq Mayús para X11 y KDE Plasma (Wayland).

En X11 muestra un chip pequeño y discreto en la esquina superior derecha cada
vez que se activa Bloq Mayús. Mientras Caps Lock siga activo, el chip
permanece visible; al desactivarlo se desvanece. No tiene decoración, no roba
el foco, no aparece en la barra de tareas y deja pasar los clics.

En Wayland no se puede colocar una ventana propia en la esquina: el
compositor decide dónde va y además le da el foco, que es justo lo que rompía
la escritura en la ventana activa. Por eso CapsChip usa wlr-layer-shell
(gtk-layer-shell) para crear una superficie OVERLAY anclada arriba a la
derecha, sin interactividad de teclado, que se muestra un instante y se va.
Si gtk-layer-shell no está disponible, cae al OSD nativo de Plasma.

Detección: XkbGetState() vía libX11 (sin procesos externos, ~13 consultas
por segundo al servidor X, coste despreciable). También funciona en Wayland
porque Plasma mantiene Xwayland y sincroniza el estado del teclado.

Uso:
    python3 capschip.py                 # backend automático (layer en Wayland)
    python3 capschip.py --backend layer # anclar arriba a la derecha (Wayland)
    python3 capschip.py --backend chip  # forzar el chip flotante (X11)
    python3 capschip.py --backend osd   # forzar el OSD de Plasma (Wayland)
    python3 capschip.py --popup         # aviso grande centrado (solo X11)
    python3 capschip.py --demo          # muestra el indicador al arrancar
    python3 capschip.py --once on       # pinta un estado y sale

Licencia: MIT.
"""

import argparse
import ctypes
import ctypes.util
import fcntl
import glob
import os
import signal
import sys
import tempfile
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")

from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

try:  # GLib >= 2.74 separa las señales Unix en su propio módulo
    from gi.repository import GLibUnix  # noqa: E402
except ImportError:  # pragma: no cover - depende de la versión de GLib
    GLibUnix = None


# ------------------------------------------------------- soporte layer-shell

def _load_layer_shell():
    """Carga GtkLayerShell si está instalado en el sistema."""
    try:
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell as _shell
        return _shell
    except (ValueError, ImportError):
        return None


GtkLayerShell = _load_layer_shell()

# Si gtk-layer-shell no está instalado pero el instalador dejó una copia en
# vendor/, hay que reiniciar el proceso con GI_TYPELIB_PATH y LD_LIBRARY_PATH
# (el cargador dinámico solo los lee al arrancar).
if GtkLayerShell is None and not os.environ.get("CAPSCHIP_VENDOR_ENV"):
    _base_dir = os.path.dirname(os.path.abspath(__file__))
    _vendor_dirs = None
    for _lib in glob.glob(os.path.join(_base_dir, "vendor", "usr", "lib", "*",
                                       "libgtk-layer-shell.so.0")):
        _lib_dir = os.path.dirname(_lib)
        _gir_dir = os.path.join(_lib_dir, "girepository-1.0")
        if os.path.isfile(os.path.join(_gir_dir, "GtkLayerShell-0.1.typelib")):
            _vendor_dirs = (_gir_dir, _lib_dir)
            break
    if _vendor_dirs is not None:
        _gir_dir, _lib_dir = _vendor_dirs
        _env = os.environ.copy()
        _env["CAPSCHIP_VENDOR_ENV"] = "1"
        _env["GI_TYPELIB_PATH"] = _gir_dir + (
            ":" + _env["GI_TYPELIB_PATH"] if _env.get("GI_TYPELIB_PATH") else "")
        _env["LD_LIBRARY_PATH"] = _lib_dir + (
            ":" + _env["LD_LIBRARY_PATH"] if _env.get("LD_LIBRARY_PATH") else "")
        try:
            os.execve(sys.executable,
                      [sys.executable, os.path.abspath(__file__)]
                      + sys.argv[1:], _env)
        except OSError:
            pass

__version__ = "1.2.0"

# ---------------------------------------------------------------- constantes

POLL_MS = 75          # cada cuánto se consulta el estado de Caps Lock
FADE_IN_MS = 90       # duración de la aparición
HOLD_MS = 1250        # tiempo visible antes de desvanecerse
FADE_OUT_MS = 260     # duración del desvanecimiento
MARGIN_TOP = 46       # separación desde el borde superior del monitor

# Colores del tema
ACCENT_ON = (1.00, 0.69, 0.13)          # ámbar  #FFB020
ACCENT_OFF = (0.55, 0.58, 0.63)         # gris   #8C949F

CSS = """
.osd-window, .chip-window {
    background-color: transparent;
}

.card {
    background-color: rgba(20, 21, 26, 0.94);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 18px;
    padding: 12px 24px 12px 12px;
    min-width: 210px;
}

.accent-on {
    background-color: #FFB020;
    border-radius: 3px;
    min-width: 4px;
}

.accent-off {
    background-color: rgba(140, 148, 159, 0.45);
    border-radius: 3px;
    min-width: 4px;
}

.title {
    color: rgba(255, 255, 255, 0.70);
    font-family: "DejaVu Sans";
    font-size: 9pt;
    font-weight: bold;
}

.state-on {
    color: #FFB020;
    font-family: "DejaVu Sans";
    font-size: 13pt;
    font-weight: bold;
}

.state-off {
    color: rgba(255, 255, 255, 0.42);
    font-family: "DejaVu Sans";
    font-size: 13pt;
    font-weight: bold;
}

.chip {
    background-color: #14161B;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 5px;
}

.chip-on {
    background-color: rgba(43, 36, 18, 0.75);
    border: 1px solid rgba(255, 176, 32, 0.55);
}

/* Aviso de Wayland (capa OVERLAY anclada arriba a la derecha) */
.wl-window, .wl-window:backdrop {
    background-color: transparent;
}

.wl-chip {
    background-color: rgba(20, 21, 26, 0.94);
    border: 1px solid rgba(255, 176, 32, 0.55);
    border-radius: 12px;
    padding: 7px 14px 7px 10px;
}

.wl-chip.off {
    border-color: rgba(255, 176, 32, 0.30);
}

.wl-icon {
    color: #FFB020;
}

.wl-icon.off {
    color: rgba(255, 176, 32, 0.55);
}

.wl-text {
    color: #FFB020;
    font-family: "DejaVu Sans";
    font-size: 10.5pt;
    font-weight: bold;
}

.wl-text.off {
    color: rgba(255, 176, 32, 0.85);
}
"""


# ------------------------------------------------------------ estado X11

class XkbStateRec(ctypes.Structure):
    """Espejo de la estructura XkbStateRec de XKBlib.h."""

    _fields_ = [
        ("group", ctypes.c_ubyte),
        ("locked_group", ctypes.c_ubyte),
        ("base_group", ctypes.c_ushort),
        ("latched_group", ctypes.c_ushort),
        ("mods", ctypes.c_ubyte),
        ("base_mods", ctypes.c_ubyte),
        ("latched_mods", ctypes.c_ubyte),
        ("locked_mods", ctypes.c_ubyte),
        ("compat_state", ctypes.c_ubyte),
        ("grab_mods", ctypes.c_ubyte),
        ("compat_grab_mods", ctypes.c_ubyte),
        ("lookup_mods", ctypes.c_ubyte),
        ("compat_lookup_mods", ctypes.c_ubyte),
        ("ptr_buttons", ctypes.c_ushort),
    ]


class CapsLockState:
    """Lee el estado de Caps Lock directamente del servidor X."""

    XKB_USE_CORE_KBD = 0x0100
    LOCK_MASK = 0x02

    def __init__(self):
        self._x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
        self._x11.XOpenDisplay.restype = ctypes.c_void_p
        self._x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self._x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self._x11.XkbGetState.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.POINTER(XkbStateRec),
        ]
        self._display = self._x11.XOpenDisplay(None)
        if not self._display:
            raise RuntimeError(
                "No se pudo abrir el servidor X (¿DISPLAY definido?)."
            )
        self._rec = XkbStateRec()

    def is_on(self):
        rc = self._x11.XkbGetState(
            ctypes.c_void_p(self._display),
            self.XKB_USE_CORE_KBD,
            ctypes.byref(self._rec),
        )
        if rc != 0:                      # error de XKB: no cambiar nada
            return None
        return bool(self._rec.locked_mods & self.LOCK_MASK)

    def close(self):
        if self._display:
            self._x11.XCloseDisplay(ctypes.c_void_p(self._display))
            self._display = None


# ------------------------------------------------------------ dibujo icono

def draw_caps_icon(cr, width, height, color):
    """Dibuja el icono clásico de Bloq Mayús: flecha hacia arriba + barra."""
    r, g, b = color
    cr.set_source_rgba(r, g, b, 1.0)

    w, h = width, height
    # barra inferior
    bar_h = h * 0.12
    cr.rectangle(w * 0.14, h - bar_h - h * 0.04, w * 0.72, bar_h)
    cr.fill()

    # tallo
    cr.rectangle(w * 0.43, h * 0.40, w * 0.14, h * 0.38)
    cr.fill()

    # cabeza de flecha
    cr.move_to(w * 0.50, h * 0.08)
    cr.line_to(w * 0.14, h * 0.44)
    cr.line_to(w * 0.86, h * 0.44)
    cr.close_path()
    cr.fill()


class CapsIcon(Gtk.DrawingArea):
    """Icono de Caps Lock coloreado según el estado."""

    def __init__(self, size=40):
        super().__init__()
        self.set_size_request(size, size)
        self._color = ACCENT_OFF
        self.connect("draw", self._on_draw)

    def set_color(self, rgb):
        self._color = rgb
        self.queue_draw()

    def _on_draw(self, _widget, cr):
        alloc = self.get_allocation()
        pad = alloc.width * 0.10
        cr.translate(pad, pad)
        draw_caps_icon(cr, alloc.width - 2 * pad, alloc.height - 2 * pad,
                       self._color)
        return False


# ------------------------------------------------------------ ventana OSD

class XShape:
    """Vacía la región de entrada de una ventana X para que los clics pasen.

    GDK no aplica bien una región de entrada vacía, así que se hace con
    XShapeCombineRectangles directamente.
    """

    SHAPE_INPUT = 2
    SHAPE_SET = 0

    def __init__(self):
        self._x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
        self._xext = ctypes.CDLL(ctypes.util.find_library("Xext"))
        self._x11.XOpenDisplay.restype = ctypes.c_void_p
        self._x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self._x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._xext.XShapeCombineRectangles.argtypes = [
            ctypes.c_void_p,  # Display *
            ctypes.c_ulong,   # Window
            ctypes.c_int,     # destKind
            ctypes.c_int,     # xOff
            ctypes.c_int,     # yOff
            ctypes.c_void_p,  # XRectangle *rects
            ctypes.c_int,     # n_rects
            ctypes.c_int,     # op
            ctypes.c_int,     # ordering
        ]
        self._display = self._x11.XOpenDisplay(None)

    def clear_input(self, xid):
        if not self._display or not xid:
            return
        dpy = ctypes.c_void_p(self._display)
        self._xext.XShapeCombineRectangles(
            dpy, ctypes.c_ulong(xid), self.SHAPE_INPUT, 0, 0,
            None, 0, self.SHAPE_SET, 0,
        )
        self._x11.XSync(dpy, 0)


_SHAPE = None


def _shape():
    global _SHAPE
    if _SHAPE is None:
        _SHAPE = XShape()
    return _SHAPE


def _make_transparent_window(css_class, click_through=True):
    """Crea una ventana sin bordes, encima de todo y con fondo RGBA."""
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False)
    win.set_resizable(False)
    win.set_app_paintable(True)
    win.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    win.set_can_focus(False)
    win.set_keep_above(True)
    win.set_title("CapsChip")
    win.get_style_context().add_class(css_class)

    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        win.set_visual(visual)

    def _on_realize(widget):
        window = widget.get_window()
        if window is None:
            return
        window.set_override_redirect(True)
        # Vaciar la región de entrada antes de mapear: así el servidor nunca
        # considera la ventana como candidata a recibir el foco ni el puntero.
        if click_through:
            try:
                _shape().clear_input(window.get_xid())
            except Exception:
                pass

    def _on_map(widget, _event):
        # El indicador es solo decorativo: los clics atraviesan la ventana.
        if click_through:
            try:
                _shape().clear_input(widget.get_window().get_xid())
            except Exception:
                pass
        return False

    win.connect("realize", _on_realize)
    win.connect("map-event", _on_map)
    return win


def _make_layer_shell_window(css_class, margin=14):
    """Ventana anclada a la esquina superior derecha con wlr-layer-shell.

    Es la única forma de colocar una superficie propia en Wayland: una capa
    OVERLAY sin interactividad de teclado. Así no roba el foco, no mueve el
    cursor de texto y los clics la atraviesan.
    """
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_namespace(win, "capschip")
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.TOP, margin)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.RIGHT, margin)
    if hasattr(GtkLayerShell, "set_keyboard_mode"):
        GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
    else:  # versiones antiguas de la librería
        GtkLayerShell.set_keyboard_interactivity(
            win, GtkLayerShell.KeyboardMode.NONE)

    win.set_decorated(False)
    win.set_resizable(False)
    win.set_app_paintable(True)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    win.get_style_context().add_class(css_class)

    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        win.set_visual(visual)

    def _on_realize(widget):
        window = widget.get_window()
        if window is not None and hasattr(window, "set_pass_through"):
            try:
                window.set_pass_through(True)
            except Exception:
                pass

    win.connect("realize", _on_realize)
    return win


def _monitor_under_pointer():
    display = Gdk.Display.get_default()
    if display is None:
        return None
    try:
        seat = display.get_default_seat()
        pointer = seat.get_pointer()
        _screen, px, py = pointer.get_position()
        monitor = display.get_monitor_at_point(px, py)
        if monitor is not None:
            return monitor
    except Exception:
        pass
    return display.get_primary_monitor() or display.get_monitor(0)


def _ease(t):
    return 1.0 - (1.0 - t) ** 3


class CapsOSD:
    """Ventana flotante que aparece al cambiar el estado de Bloq Mayús."""

    def __init__(self):
        self.win = _make_transparent_window("osd-window")

        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        card.get_style_context().add_class("card")

        self.accent = Gtk.Box()
        self.accent.set_size_request(5, 34)
        self.accent.set_valign(Gtk.Align.CENTER)

        self.icon = CapsIcon(40)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_box.set_valign(Gtk.Align.CENTER)

        self.title = Gtk.Label(label="BLOQ MAYÚS")
        self.title.get_style_context().add_class("title")
        self.title.set_xalign(0.0)
        self.title.set_use_markup(False)

        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(1100))
        self.title.set_attributes(attrs)

        self.state = Gtk.Label(label="ACTIVADO")
        self.state.set_xalign(0.0)

        text_box.pack_start(self.title, False, False, 0)
        text_box.pack_start(self.state, False, False, 0)

        card.pack_start(self.accent, False, False, 0)
        card.pack_start(self.icon, False, False, 0)
        card.pack_start(text_box, False, False, 0)

        self.win.add(card)

        self._hold_id = None
        self._fade_id = None
        self._place_id = None
        self._on = None

        self.win.connect("size-allocate", self._on_size_allocate)

    # -- colocación ------------------------------------------------------

    def _on_size_allocate(self, _widget, _alloc):
        if self.win.get_visible():
            self._place()

    def _place(self):
        monitor = _monitor_under_pointer()
        if monitor is None:
            return
        geo = monitor.get_geometry()
        scale = monitor.get_scale_factor() or 1
        width, height = self.win.get_size()
        if width <= 1 or height <= 1:
            return
        x = geo.x + (geo.width - width) // 2
        y = geo.y + MARGIN_TOP * scale
        self.win.move(x, y)

    # -- estilo ----------------------------------------------------------

    def _apply_style(self, on):
        accent = ACCENT_ON if on else ACCENT_OFF
        ctx = self.accent.get_style_context()
        ctx.remove_class("accent-on")
        ctx.remove_class("accent-off")
        ctx.add_class("accent-on" if on else "accent-off")

        self.icon.set_color(accent)

        ctx = self.state.get_style_context()
        ctx.remove_class("state-on")
        ctx.remove_class("state-off")
        ctx.add_class("state-on" if on else "state-off")
        self.state.set_text("ACTIVADO" if on else "DESACTIVADO")

    # -- animación -------------------------------------------------------

    def _cancel_timers(self):
        for attr in ("_hold_id", "_fade_id", "_place_id"):
            tid = getattr(self, attr)
            if tid:
                GLib.source_remove(tid)
                setattr(self, attr, None)

    def _animate(self, target, duration_ms, done):
        start = self.win.get_opacity()
        steps = max(1, int(duration_ms / 15))
        counter = {"i": 0}

        def tick():
            counter["i"] += 1
            t = min(1.0, counter["i"] / steps)
            self.win.set_opacity(start + (target - start) * _ease(t))
            if t >= 1.0:
                self._fade_id = None
                if done:
                    done()
                return False
            return True

        self._fade_id = GLib.timeout_add(15, tick)

    def flash(self, on):
        """Muestra el OSD con el estado indicado."""
        self._on = on
        self._apply_style(on)
        self._cancel_timers()

        already_visible = self.win.get_visible()
        if not already_visible:
            self.win.show_all()
            self.win.set_opacity(0.0)
            self._place()
            self._place_id = GLib.timeout_add(30, self._late_place)

        self._animate(1.0, FADE_IN_MS, self._start_hold)

    def _late_place(self):
        # Recoloca cuando GTK ya conoce el tamaño real (primer mapeo).
        self._place_id = None
        self._place()
        return False

    def _start_hold(self):
        self._hold_id = GLib.timeout_add(HOLD_MS, self._begin_fade_out)

    def _begin_fade_out(self):
        self._hold_id = None
        self._animate(0.0, FADE_OUT_MS, self.win.hide)
        return False

    def apply(self, on, initial=False):
        if initial:
            return
        self.flash(on)


class CapsChip:
    """Chip pequeño en la esquina superior derecha.

    Aparece con un fundido al activar Bloq Mayús y se queda visible mientras
    siga activo. Al desactivarlo se muestra en gris un instante y se desvanece.
    Se coloca dentro del área útil del monitor, así que no se mete bajo la
    barra de tareas ni bajo el panel de XFCE.
    """

    MARGIN = 12
    LINGER_MS = 420     # tiempo en gris antes de desaparecer

    def __init__(self):
        self.win = _make_transparent_window("chip-window")

        box = Gtk.Box()
        box.get_style_context().add_class("chip")
        self.box = box

        self.icon = CapsIcon(22)
        box.pack_start(self.icon, False, False, 0)
        self.win.add(box)

        self._fade_id = None
        self._hold_id = None
        self._place_id = None
        self._visible = False

        self.win.connect("size-allocate", self._on_size_allocate)

    # -- colocación ------------------------------------------------------

    def _on_size_allocate(self, _widget, _alloc):
        if self.win.get_visible():
            self._place()

    def _place(self):
        monitor = _monitor_under_pointer()
        if monitor is None:
            return
        area = monitor.get_workarea()
        width, height = self.win.get_size()
        if width <= 1 or height <= 1:
            return
        x = area.x + area.width - width - self.MARGIN
        y = area.y + self.MARGIN
        self.win.move(x, y)

    def _late_place(self):
        self._place_id = None
        self._place()
        return False

    # -- animación -------------------------------------------------------

    def _cancel_timers(self):
        for attr in ("_fade_id", "_hold_id", "_place_id"):
            tid = getattr(self, attr)
            if tid:
                GLib.source_remove(tid)
                setattr(self, attr, None)

    def _animate(self, target, duration_ms, done=None):
        start = self.win.get_opacity()
        steps = max(1, int(duration_ms / 15))
        counter = {"i": 0}

        def tick():
            counter["i"] += 1
            t = min(1.0, counter["i"] / steps)
            self.win.set_opacity(start + (target - start) * _ease(t))
            if t >= 1.0:
                self._fade_id = None
                if done:
                    done()
                return False
            return True

        self._fade_id = GLib.timeout_add(15, tick)

    def _fade_out(self):
        self._hold_id = None
        self._animate(0.0, FADE_OUT_MS, self._hide)
        return False

    def _hide(self):
        self.win.hide()
        self._visible = False

    # -- estado ----------------------------------------------------------

    def apply(self, on, initial=False):
        self._cancel_timers()
        self.icon.set_color(ACCENT_ON if on else ACCENT_OFF)

        ctx = self.box.get_style_context()
        if on:
            ctx.add_class("chip-on")
        else:
            ctx.remove_class("chip-on")

        if on:
            if not self.win.get_visible():
                self.win.show_all()
                self.win.set_opacity(0.0)
                self._place()
                self._place_id = GLib.timeout_add(30, self._late_place)
            self._visible = True
            self._animate(1.0, FADE_IN_MS)
        else:
            if not self._visible:
                return
            if initial:
                self._hide()
                return
            # deja ver el estado desactivado un instante antes de irse
            self._hold_id = GLib.timeout_add(self.LINGER_MS, self._fade_out)


class WaylandChip:
    """Aviso en la esquina superior derecha sobre wlr-layer-shell.

    Se muestra un instante (la mitad de lo que duraba el OSD de Plasma) y se
    va con un fundido. La superficie vive en la capa OVERLAY y se declara sin
    interactividad de teclado, así que no roba el foco ni el cursor de texto.
    """

    MARGIN = 14
    HOLD_MS = 900
    FADE_IN_MS = 90
    FADE_OUT_MS = 200

    def __init__(self):
        self.win = _make_layer_shell_window("wl-window", self.MARGIN)

        box = Gtk.Box(spacing=8)
        box.get_style_context().add_class("wl-chip")
        self.box = box

        theme = Gtk.IconTheme.get_default()
        name = ("caps-lock-symbolic" if theme.has_icon("caps-lock-symbolic")
                else "input-keyboard-symbolic")
        self.icon = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        self.icon.set_pixel_size(22)
        self.icon.get_style_context().add_class("wl-icon")

        self.label = Gtk.Label(label="BLOQ MAYÚS ACTIVADO")
        self.label.get_style_context().add_class("wl-text")

        box.pack_start(self.icon, False, False, 0)
        box.pack_start(self.label, False, False, 0)
        self.win.add(box)

        self._fade_id = None
        self._hold_id = None

    def _cancel_timers(self):
        for attr in ("_fade_id", "_hold_id"):
            tid = getattr(self, attr)
            if tid:
                GLib.source_remove(tid)
                setattr(self, attr, None)

    def _animate(self, target, duration_ms, done=None):
        start = self.win.get_opacity()
        steps = max(1, int(duration_ms / 15))
        counter = {"i": 0}

        def tick():
            counter["i"] += 1
            t = min(1.0, counter["i"] / steps)
            self.win.set_opacity(start + (target - start) * _ease(t))
            if t >= 1.0:
                self._fade_id = None
                if done:
                    done()
                return False
            return True

        self._fade_id = GLib.timeout_add(15, tick)

    def _style(self, on):
        for ctx in (self.box.get_style_context(),
                    self.icon.get_style_context(),
                    self.label.get_style_context()):
            if on:
                ctx.remove_class("off")
            else:
                ctx.add_class("off")
        self.label.set_text("BLOQ MAYÚS ACTIVADO" if on
                            else "BLOQ MAYÚS DESACTIVADO")

    def _hide(self):
        self.win.hide()

    def _begin_fade_out(self):
        self._hold_id = None
        self._animate(0.0, self.FADE_OUT_MS, self._hide)
        return False

    def apply(self, on, initial=False):
        if initial and not on:
            return
        self._cancel_timers()
        self._style(on)
        if not self.win.get_visible():
            self.win.show_all()
            self.win.set_opacity(0.0)
        self._animate(1.0, self.FADE_IN_MS)
        self._hold_id = GLib.timeout_add(self.HOLD_MS, self._begin_fade_out)


# ------------------------------------------------------------ OSD de Plasma

def wayland_session():
    """¿Estamos en Wayland? (aunque el proceso hable con Xwayland)."""
    return (
        os.environ.get("XDG_SESSION_TYPE") == "wayland"
        or bool(os.environ.get("WAYLAND_DISPLAY"))
    )


def gdk_is_wayland():
    """¿La ventana de GTK se está dibujando con el backend Wayland?"""
    display = Gdk.Display.get_default()
    return display is not None and "Wayland" in type(display).__name__


class PlasmaOSD:
    """Aviso nativo de KDE Plasma a través del servicio OSD de plasmashell.

    No crea ninguna ventana: plasmashell dibuja su OSD (el mismo del volumen
    o el brillo), que no recibe el foco y desaparece solo. Es la forma fiable
    de mostrar un aviso superpuesto en Wayland sin quitarle el cursor de texto
    a la ventana en la que estás escribiendo.
    """

    BUS_NAME = "org.kde.plasmashell"
    OBJECT_PATH = "/org/kde/osdService"
    INTERFACE = "org.kde.osdService"
    ICON = "input-keyboard"

    @classmethod
    def available(cls):
        """¿Hay un plasmashell escuchando en el bus de sesión?"""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            reply = bus.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameHasOwner",
                GLib.Variant("(s)", (cls.BUS_NAME,)),
                None,
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            owned, = reply.unpack()
            return bool(owned)
        except GLib.Error:
            return False

    def __init__(self):
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._warned = False

    def _warn(self, message):
        if self._warned:
            return
        self._warned = True
        print("CapsChip: %s" % message, file=sys.stderr)

    def show(self, text):
        try:
            self._bus.call(
                self.BUS_NAME,
                self.OBJECT_PATH,
                self.INTERFACE,
                "showText",
                GLib.Variant("(ss)", (self.ICON, text)),
                None,
                Gio.DBusCallFlags.NONE,
                1500,
                None,
                self._on_shown,
                None,
            )
        except GLib.Error as err:
            self._warn("no se pudo mostrar el OSD: %s" % err.message)

    def _on_shown(self, bus, result, _data):
        try:
            bus.call_finish(result)
        except GLib.Error as err:
            self._warn("no se pudo mostrar el OSD: %s" % err.message)

    def apply(self, on, initial=False):
        if initial and not on:
            return
        self.show("BLOQ MAYÚS ACTIVADO" if on else "BLOQ MAYÚS DESACTIVADO")


# ------------------------------------------------------------------ main

def acquire_single_instance():
    """Evita dos indicadores a la vez (autostart + arranque manual).

    Devuelve el descriptor del bloqueo, None si ya hay otra instancia, o
    False si no se pudo crear el archivo (se sigue sin bloqueo).
    """
    name = "capschip-%d.lock" % os.getuid()
    candidates = []
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        candidates.append(os.path.join(runtime, name))
    candidates.append(os.path.join(tempfile.gettempdir(), name))
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    candidates.append(os.path.join(cache, name))

    for path in candidates:
        try:
            handle = open(path, "w")
        except OSError:
            continue
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return None
        handle.write(str(os.getpid()))
        handle.flush()
        return handle
    return False


def select_backend(preference):
    """Decide qué backend usar: 'layer', 'chip' (X11) u 'osd' (Plasma).

    Devuelve None si no hay ninguno que pueda funcionar de forma segura.
    """
    if preference in ("layer", "chip", "osd"):
        return preference

    if wayland_session():
        if GtkLayerShell is not None and gdk_is_wayland():
            return "layer"
        # Sin layer-shell, queda el OSD de plasmashell. Al iniciar sesión
        # puede tardar un instante en registrarse en el bus: hasta 5 s.
        for _ in range(25):
            if PlasmaOSD.available():
                return "osd"
            time.sleep(0.2)
        print(
            "CapsChip: en Wayland necesito gtk-layer-shell para el aviso en "
            "la esquina, o el OSD de KDE Plasma. Instala "
            "gir1.2-gtklayershell-0.1 o arranca una sesión de Plasma.",
            file=sys.stderr,
        )
        return None
    return "chip"


def create_indicator(backend, popup):
    if backend == "layer":
        return WaylandChip()
    if backend == "osd":
        try:
            return PlasmaOSD()
        except GLib.Error as err:
            print("CapsChip: no se pudo abrir el bus de sesión: %s"
                  % err.message, file=sys.stderr)
            return None
    return CapsOSD() if popup else CapsChip()


def main():
    GLib.set_prgname("capschip")
    GLib.set_application_name("CapsChip")

    parser = argparse.ArgumentParser(
        description="Indicador gráfico de Bloq Mayús para X11 y KDE Plasma."
    )
    parser.add_argument("--backend", choices=["auto", "layer", "chip", "osd"],
                        default="auto",
                        help="cómo mostrar el aviso (auto por defecto)")
    parser.add_argument("--popup", action="store_true",
                        help="aviso grande centrado en vez del chip (X11)")
    parser.add_argument("--demo", action="store_true",
                        help="mostrar el indicador al iniciar (prueba)")
    parser.add_argument("--once", choices=["on", "off"],
                        help="pintar un estado una vez y salir")
    parser.add_argument("--version", action="version",
                        version="CapsChip %s" % __version__)
    args = parser.parse_args()

    backend = select_backend(args.backend)
    if backend is None:
        return 1
    print("CapsChip %s (backend: %s)" % (__version__, backend),
          file=sys.stderr)

    if backend == "layer" and (GtkLayerShell is None or not gdk_is_wayland()):
        print("CapsChip: el backend layer necesita GTK sobre Wayland y "
              "gtk-layer-shell (gir1.2-gtklayershell-0.1).", file=sys.stderr)
        return 1

    if backend == "chip" and wayland_session():
        print("CapsChip: aviso: en Wayland el chip no se puede colocar y "
              "puede quitar el foco; usa el backend layer u osd.",
              file=sys.stderr)

    if backend == "chip" and not Gdk.Display.get_default():
        print("Error: no hay servidor X disponible.", file=sys.stderr)
        return 1

    lock = None
    if not args.once and not args.demo:
        lock = acquire_single_instance()
        if lock is None:
            print("Ya hay una instancia de CapsChip en ejecución.",
                  file=sys.stderr)
            return 0

    try:
        caps = CapsLockState()
    except Exception as err:
        print("Error: %s" % err, file=sys.stderr)
        return 1
    initial = caps.is_on()

    if backend in ("chip", "layer"):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    indicator = create_indicator(backend, args.popup)
    if indicator is None:
        caps.close()
        return 1
    state = {"last": bool(initial)}

    if args.once:
        indicator.apply(args.once == "on")
        loop = GLib.MainLoop()
        GLib.timeout_add(700, lambda: (loop.quit(), False)[1])
        loop.run()
        caps.close()
        return 0

    if args.demo:
        GLib.timeout_add(300, lambda: (indicator.apply(True), False)[1])
        GLib.timeout_add(2400, lambda: (indicator.apply(False), False)[1])
    else:
        indicator.apply(state["last"], initial=True)

    def poll():
        current = caps.is_on()
        if current is None:
            return True
        if current != state["last"]:
            state["last"] = current
            indicator.apply(current)
        return True

    GLib.timeout_add(POLL_MS, poll)

    loop = GLib.MainLoop()

    def _quit(*_args):
        caps.close()
        loop.quit()
        return False

    add_signal = (GLibUnix.signal_add if GLibUnix is not None
                  else GLib.unix_signal_add)
    for sig in (signal.SIGINT, signal.SIGTERM):
        add_signal(GLib.PRIORITY_HIGH, sig, _quit)

    loop.run()
    caps.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
