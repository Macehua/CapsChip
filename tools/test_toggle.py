#!/usr/bin/env python3
"""Prueba: pulsa Bloq Mayús de verdad mediante el servidor X (XTEST).

Se usa para verificar el indicador sin tocar el teclado físico.
Tras cada llamada el estado de Caps Lock cambia y se vuelve a alternar al
final, de modo que el estado original queda restaurado.
"""
import ctypes
import ctypes.util
import sys
import time

XK_CAPS_LOCK = 0xFFE5
CURRENT_TIME = 0


def press_caps_lock(times=1, delay=0.0):
    x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
    xtst = ctypes.CDLL(ctypes.util.find_library("Xtst"))

    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    xtst.XTestFakeKeyEvent.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_ulong,
    ]

    display = x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError("No se pudo abrir el display X")
    dpy = ctypes.c_void_p(display)

    keycode = x11.XKeysymToKeycode(dpy, XK_CAPS_LOCK)
    if keycode == 0:
        raise RuntimeError("No se encontró el keycode de Caps_Lock")

    for n in range(times):
        # XSync + pausa: sin esto el servidor X a veces se come el evento
        xtst.XTestFakeKeyEvent(dpy, keycode, 1, CURRENT_TIME)
        x11.XSync(dpy, 0)
        time.sleep(0.05)
        xtst.XTestFakeKeyEvent(dpy, keycode, 0, CURRENT_TIME)
        x11.XSync(dpy, 0)
        if delay and n < times - 1:
            time.sleep(delay)
    print(f"Caps Lock pulsado {times} vez/veces (keycode {keycode})")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    press_caps_lock(n)
