# CapsChip

**Indicador gráfico de Bloq Mayús para Linux (X11).**

Un chip pequeño y discreto en la esquina superior derecha que aparece al
activar **Caps Lock** y se queda ahí mientras sigas escribiendo en mayúsculas.
Cuando lo desactivas, se desvanece.

<p align="center">
  <img src="docs/preview.png" alt="CapsChip en la esquina superior derecha" width="150">
</p>

```
Activo   →  chip ámbar con el icono de Bloq Mayús, borde cálido, fijo en la esquina
Inactivo →  se pone gris un instante y desaparece con un fundido
```

## Por qué existe

Las laptops tienen un LED de Bloq Mayús; los teclados de escritorio, no
siempre. Y en XFCE no hay ningún aviso integrado. Escribir una contraseña en
mayúsculas sin darte cuenta es un clásico.

CapsChip resuelve eso con un único archivo Python sin dependencias más allá
de PyGObject, sin demonios raros y sin tocar tu configuración del teclado.

## Características

- **Discreto:** chip de 34 px en la esquina, no un cartel en medio de la pantalla.
- **Persistente mientras está activo:** si te olvidas, lo ves.
- **No molesta:** sin bordes, fuera de la barra de tareas, no roba el foco y
  los clics lo atraviesan (no bloquea botones debajo).
- **Respeta tu panel:** se coloca dentro del área útil, así que no queda tapado
  por el panel de XFCE ni por el dock.
- **Multi-monitor:** aparece en el monitor donde tienes el puntero.
- **Sin permisos especiales:** lee el estado con `XkbGetState`, no con atajos
  globales ni con `xdotool`.
- **Instancia única:** no se duplica si lo arrancas dos veces.
- **Arranque automático:** opción incluida en el instalador.

## Requisitos

- Linux con **X11** (funciona en XFCE, GNOME/X11, KDE/X11, i3, openbox…).
  **No funciona en Wayland puro**, porque el servidor no expone el estado de
  Caps Lock a clientes X.
- Python 3
- GTK 3 + PyGObject

En Debian/Ubuntu:

```bash
sudo apt install python3-gi gir1.2-gtk-3.0
```

## Instalación

```bash
git clone https://github.com/Macehua/CapsChip.git
cd CapsChip
./install.sh
```

El instalador copia el programa a `~/.local/share/capschip/`, crea la entrada
de arranque automático en `~/.config/autostart/` y lo deja corriendo.

Para desinstalarlo:

```bash
./install.sh --uninstall
```

### Sin instalador

```bash
python3 capschip.py
```

## Uso

```bash
python3 capschip.py             # chip en la esquina (por defecto)
python3 capschip.py --popup     # aviso grande centrado en la parte superior
python3 capschip.py --demo      # muestra el indicador al arrancar (prueba)
python3 capschip.py --once on   # pinta el estado y sale
python3 capschip.py --version
```

También puedes poner un lanzador en tu panel o un atajo de teclado que ejecute
`capschip.py`.

## Personalización

Todo está al principio de `capschip.py`:

```python
POLL_MS     = 75     # cada cuánto se consulta el estado (ms)
FADE_IN_MS  = 90     # aparición
FADE_OUT_MS = 260    # desvanecimiento
MARGIN_TOP  = 46     # margen del modo --popup
ACCENT_ON   = (1.00, 0.69, 0.13)   # color activo (ámbar)
ACCENT_OFF  = (0.55, 0.58, 0.63)   # color inactivo (gris)
```

Y en `CapsChip`:

```python
MARGIN    = 12     # separación a la esquina
LINGER_MS = 420    # cuánto sigue en gris al desactivar
```

El tamaño del chip se cambia en `CapsIcon(22)`, y los colores y el radio en el
bloque `CSS`, cerca del principio del archivo.

## Cómo funciona

- **Detección:** `XkbGetState()` vía `libX11` (ctypes) cada 75 ms. Una consulta
  al servidor X cuesta microsegundos; el proceso en reposo no llega al 0,1 % de CPU.
- **Dibujo:** una `Gtk.Window` sin decorar con visual RGBA, icono dibujado con
  Cairo (no depende de fuentes con el glifo de Bloq Mayús).
- **Sin interferencias:** la ventana es *override-redirect*, se mantiene por
  encima, no pide foco y su región de entrada X se vacía con
  `XShapeCombineRectangles` para que los clics la atraviesen.
- **Posición:** `Gdk.Monitor.get_workarea()` del monitor bajo el puntero.

## Solución de problemas

**No aparece nada**

```bash
# ¿hay una instancia viva?
pgrep -af capschip.py

# ejecútalo en primer plano para ver errores
python3 ~/.local/share/capschip/capschip.py

# ¿el servidor X ve el cambio?
xset q | grep -i "caps lock"
```

**Estoy en Wayland**

```bash
echo $XDG_SESSION_TYPE   # si dice "wayland", usa una sesión X11
```

**No arranca al iniciar sesión**

Comprueba que existe `~/.config/autostart/capschip.desktop` y que la ruta del
`Exec=` es correcta.

## English

CapsChip is a tiny Caps Lock indicator for X11 desktops. A 34 px chip fades in
at the top-right corner when Caps Lock is on and stays there while it is
active; it fades out when you turn it off. Borderless, always-on-top, does not
take focus and clicks pass through. Single Python file, GTK 3 + PyGObject, MIT
licensed. X11 only (no pure Wayland).

## Licencia

[MIT](LICENSE) © 2026 Macehua
