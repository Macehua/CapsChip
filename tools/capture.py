#!/usr/bin/env python3
"""Captura la pantalla completa a PNG usando GDK (X11)."""
import sys

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf  # noqa: E402


def capture(path, crop=None):
    root = Gdk.get_default_root_window()
    width, height = root.get_width(), root.get_height()
    pixbuf = Gdk.pixbuf_get_from_window(root, 0, 0, width, height)
    if pixbuf is None:
        raise RuntimeError("No se pudo capturar la pantalla")
    if crop:
        x, y, w, h = crop
        x = max(0, min(x, width - 1))
        y = max(0, min(y, height - 1))
        w = min(w, width - x)
        h = min(h, height - y)
        pixbuf = Gdk.pixbuf_new_subpixbuf(pixbuf, x, y, w, h)

    # Fondo opaco: la captura puede traer canal alfa en zonas transparentes.
    dest = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8,
                          pixbuf.get_width(), pixbuf.get_height())
    pixbuf.composite(dest, 0, 0, pixbuf.get_width(), pixbuf.get_height(),
                     0, 0, 1.0, 1.0, GdkPixbuf.InterpType.NEAREST, 255)
    dest.savev(path, "png", [], [])
    print(f"{path}: {dest.get_width()}x{dest.get_height()}")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "shot.png"
    region = None
    if len(sys.argv) == 6:
        region = tuple(int(v) for v in sys.argv[2:6])
    capture(out, region)
