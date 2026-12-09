# CapsChip

**Indicador gráfico de Bloq Mayús para Linux.**

- **X11:** un chip pequeño en la esquina superior derecha mientras Caps Lock
  está activo.
- **Wayland (KDE Plasma, sway…):** un cuadro pequeño con el icono ámbar
  anclado arriba a la derecha. Mientras Caps Lock sigue activo se queda ahí
  como un vigilante; al desactivarlo se pone blanco un instante y se va. Usa
  `wlr-layer-shell`, así que no abre una ventana normal, no roba el foco y no
  hace desaparecer el cursor de texto de la ventana en la que escribes.

<p align="center">
  <img src="docs/preview.png" alt="CapsChip en la esquina superior derecha" width="150">
</p>

```
X11     →  chip cuadrado ámbar con el icono de Bloq Mayús, fijo en la esquina
Wayland →  el mismo cuadro anclado arriba a la derecha; blanco al desactivar
```

## Por qué existe

Las laptops tienen un LED de Bloq Mayús; los teclados de escritorio, no
siempre. Escribir una contraseña en mayúsculas sin darte cuenta es un clásico.

CapsChip resuelve eso con un único archivo Python sin dependencias más allá
de PyGObject, sin demonios raros y sin tocar tu configuración del teclado.

## Características

- **Discreto:** un cuadro de ~34 px con el icono, en la esquina, nunca un
  cartel en medio de la pantalla.
- **No molesta:** en X11 el chip no tiene bordes, no aparece en la barra de
  tareas, no roba el foco y los clics lo atraviesan. En Wayland la superficie
  va en una capa *overlay* sin interactividad de teclado y con la región de
  entrada vacía: ni foco, ni cursor, ni clics bloqueados.
- **Vigilante:** mientras Caps Lock está activo, el icono ámbar se queda en
  la esquina (también en Wayland) y se va al desactivarlo.
- **Respeta tu panel:** el chip se coloca dentro del área útil, así que no
  queda tapado por el panel de XFCE ni por el dock.
- **Multi-monitor:** aparece en el monitor donde está el puntero.
- **Sin permisos especiales:** lee el estado con `XkbGetState`, no con atajos
  globales ni con `xdotool`.
- **Instancia única:** no se duplica si lo arrancas dos veces.
- **Arranque automático:** opción incluida en el instalador.

## Requisitos

- Linux con **X11** (XFCE, GNOME/X11, KDE/X11, i3, openbox…).
- **Wayland** con soporte de `wlr-layer-shell` (KDE Plasma, sway, Hyprland…).
  Para leer el estado de Caps Lock se usa Xwayland, que Plasma arranca
  siempre; en sesiones Wayland sin Xwayland la detección no funciona.
- En Wayland hace falta **gtk-layer-shell**. Si no está instalada en el
  sistema, el instalador descarga el paquete de la distro y usa una copia
  local en `~/.local/share/capschip/vendor/` (sin root). Si tampoco se puede,
  CapsChip cae al OSD nativo de Plasma.
- Python 3
- GTK 3 + PyGObject

En Debian/Ubuntu:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0
# opcional, para el aviso anclado en Wayland:
sudo apt install gir1.2-gtklayershell-0.1
```

## Instalación

```bash
git clone https://github.com/Macehua/CapsChip.git
cd CapsChip
./install.sh
```

El instalador copia el programa a `~/.local/share/capschip/`, crea la entrada
de arranque automático en `~/.config/autostart/` y lo deja corriendo. Si
faltan gtk-layer-shell y el sistema usa apt, deja una copia local del paquete
para poder anclar el aviso sin permisos de root.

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
python3 capschip.py                 # backend automático (recomendado)
python3 capschip.py --backend layer # anclar arriba a la derecha (Wayland)
python3 capschip.py --backend chip  # chip flotante (X11)
python3 capschip.py --backend osd   # OSD nativo de Plasma (Wayland)
python3 capschip.py --popup         # aviso grande centrado (solo X11)
python3 capschip.py --demo          # muestra el indicador al arrancar
python3 capschip.py --once on       # pinta un estado y sale
python3 capschip.py --version
```

El backend automático elige `layer` en Wayland (si gtk-layer-shell está
disponible), `osd` si solo hay OSD de Plasma y `chip` en X11.

Al arrancar, CapsChip escribe una línea en stderr con el backend elegido:

```
CapsChip 1.2.0 (backend: layer)
```

También puedes poner un lanzador en tu panel o un atajo de teclado que ejecute
`capschip.py`.

## Personalización

Todo está al principio de `capschip.py`:

```python
POLL_MS     = 75     # cada cuánto se consulta el estado (ms)
FADE_IN_MS  = 90     # aparición del chip X11
FADE_OUT_MS = 260    # desvanecimiento del chip X11
MARGIN_TOP  = 46     # margen del modo --popup
ACCENT_ON   = (1.00, 0.69, 0.13)   # color activo (ámbar)
ACCENT_OFF  = (0.55, 0.58, 0.63)   # color inactivo (gris)
```

En `CapsChip` (X11):

```python
MARGIN    = 12     # separación a la esquina
LINGER_MS = 420    # cuánto sigue en gris al desactivar
```

En `WaylandChip` (chip de Wayland):

```python
MARGIN       = 12     # separación a la esquina
LINGER_MS    = 420    # cuánto sigue en blanco al desactivar
FADE_IN_MS   = 90
FADE_OUT_MS  = 200
```

Los colores del chip de Wayland están en el bloque `CSS`, en las reglas
`.wl-icon` y `.wl-chip`:

```css
.wl-icon { color: #FFB020; }   /* activado: ámbar */
.wl-icon.off { color: #FFFFFF; }  /* desactivado: blanco */
```

El icono es `caps-lock-symbolic` (con `input-keyboard-symbolic` como respaldo).

## Cómo funciona

- **Detección:** `XkbGetState()` vía `libX11` (ctypes) cada 75 ms. En Wayland
  se consulta a Xwayland, que Plasma mantiene y sincroniza con el teclado.
- **Wayland (chip):** una superficie `wlr-layer-shell` en la capa `OVERLAY`,
  anclada a los bordes superior y derecho, con `keyboard_interactivity = none`
  y la región de entrada vacía (`set_pass_through`). La dibuja GTK con un
  fondo RGBA y el icono en ámbar; se queda mientras Caps Lock siga activo y
  al desactivar pasa a blanco y se desvanece.
- **X11 (chip):** una `Gtk.Window` sin decorar con visual RGBA, icono dibujado
  con Cairo, *override-redirect*, siempre encima, sin foco y con la región de
  entrada X vaciada con `XShapeCombineRectangles` para que los clics la
  atraviesen.
- **Respaldo sin gtk-layer-shell:** se llama por D-Bus a
  `org.kde.plasmashell /org/kde/osdService org.kde.osdService.showText`, que
  dibuja el OSD del escritorio. Menos bonito, pero sin ventanas ni foco.

### Por qué hizo falta layer-shell

Un cliente Wayland no puede colocar sus ventanas: la posición la decide el
compositor. Con una ventana normal, KWin la centraba y además le daba el
foco, con lo que al pulsar Bloq Mayús el cursor de texto se iba de la ventana
activa y se dejaba de escribir. La extensión `wlr-layer-shell` permite anclar
la superficie a una esquina y declararla sin interactividad de teclado; es la
solución que usa el propio panel de Plasma.

## Solución de problemas

**No aparece nada**

```bash
# ¿hay una instancia viva?
pgrep -af capschip.py

# ejecútalo en primer plano para ver el backend y los errores
python3 ~/.local/share/capschip/capschip.py

# ¿el servidor X ve el cambio?
xset q | grep -i "caps lock"
```

**Wayland: no sale el aviso arriba a la derecha**

Mira el backend en el journal:

```bash
journalctl --user -b | grep CapsChip | tail
```

Si dice `backend: osd`, faltan gtk-layer-shell y la copia local. Instálala:

```bash
sudo apt install gir1.2-gtklayershell-0.1
```

y vuelve a ejecutar `./install.sh`. También puedes forzarlo con
`--backend layer` para ver el error exacto.

**Estoy en Wayland y tampoco sale el OSD**

Comprueba que plasmashell responde:

```bash
qdbus6 org.kde.plasmashell /org/kde/osdService \
    org.kde.osdService.showText input-keyboard "prueba"
```

Si ese comando no muestra nada, el problema es de la sesión de Plasma, no de
CapsChip.

**No arranca al iniciar sesión**

Comprueba que existe `~/.config/autostart/capschip.desktop` y que la ruta del
`Exec=` es correcta.

## English

CapsChip is a tiny Caps Lock indicator. It shows a small square chip with the
Caps Lock icon in the top-right corner while Caps Lock is on; on Wayland the
chip is anchored with wlr-layer-shell, and turning Caps Lock off makes it
white for a moment before it fades away. The surface has no keyboard
interactivity and an empty input region, so it never steals focus or the text
cursor. If gtk-layer-shell is unavailable, it falls back to Plasma's native
OSD. Single Python file, GTK 3 + PyGObject, MIT licensed.

## Licencia

[MIT](LICENSE) © 2026 Macehua
