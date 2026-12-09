# CapsChip

**Indicador gráfico de Bloq Mayús para Linux.**

En X11 muestra un chip pequeño y discreto en la esquina superior derecha
mientras **Caps Lock** está activo. En **KDE Plasma con Wayland** usa el OSD
nativo del escritorio: un aviso que no abre ventanas, no roba el foco y no
hace desaparecer el cursor de texto de la ventana en la que escribes.

<p align="center">
  <img src="docs/preview.png" alt="CapsChip en la esquina superior derecha" width="150">
</p>

```
X11     →  chip ámbar con el icono de Bloq Mayús, fijo en la esquina
Wayland →  OSD de Plasma al activar y al desactivar (sin ventana propia)
```

## Por qué existe

Las laptops tienen un LED de Bloq Mayús; los teclados de escritorio, no
siempre. Escribir una contraseña en mayúsculas sin darte cuenta es un clásico.

CapsChip resuelve eso con un único archivo Python sin dependencias más allá
de PyGObject, sin demonios raros y sin tocar tu configuración del teclado.

## Características

- **Discreto:** chip de 34 px en la esquina (X11) o el OSD nativo de Plasma
  (Wayland), no un cartel en medio de la pantalla.
- **No molesta:** en X11 el chip no tiene bordes, no aparece en la barra de
  tareas, no roba el foco y los clics lo atraviesan. En Wayland el aviso lo
  dibuja plasmashell, así que tampoco interfiere con el teclado ni con el
  puntero.
- **Respeta tu panel:** el chip se coloca dentro del área útil, así que no
  queda tapado por el panel de XFCE ni por el dock.
- **Multi-monitor:** el chip aparece en el monitor donde tienes el puntero.
- **Sin permisos especiales:** lee el estado con `XkbGetState`, no con atajos
  globales ni con `xdotool`.
- **Instancia única:** no se duplica si lo arrancas dos veces.
- **Arranque automático:** opción incluida en el instalador.

## Requisitos

- Linux con **X11** (XFCE, GNOME/X11, KDE/X11, i3, openbox…) **o KDE Plasma
  en Wayland**.
- En Wayland se necesita **plasmashell** (viene con Plasma) para mostrar el
  OSD. Otras sesiones Wayland (GNOME, sway…) no están soportadas: no exponen
  una forma de mostrar un aviso superpuesto sin crear una ventana.
- En Wayland también se necesita **Xwayland**, que Plasma arranca siempre, para
  leer el estado de Caps Lock.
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
python3 capschip.py                 # backend automático (recomendado)
python3 capschip.py --backend osd   # forzar el OSD de Plasma
python3 capschip.py --backend chip  # forzar el chip flotante (X11)
python3 capschip.py --popup         # aviso grande centrado (solo X11)
python3 capschip.py --demo          # muestra el indicador al arrancar
python3 capschip.py --once on       # pinta un estado y sale
python3 capschip.py --version
```

El backend automático elige `osd` en una sesión Wayland de Plasma y `chip` en
X11. **No uses `--backend chip` en Wayland**: el compositor coloca la ventana
donde quiere y le da el foco, que es justo el problema que se corrigió.

También puedes poner un lanzador en tu panel o un atajo de teclado que ejecute
`capschip.py`.

## Personalización

Todo está al principio de `capschip.py`:

```python
POLL_MS     = 75     # cada cuánto se consulta el estado (ms)
FADE_IN_MS  = 90     # aparición del chip
FADE_OUT_MS = 260    # desvanecimiento del chip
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
bloque `CSS`, cerca del principio del archivo. En Wayland, el icono y el texto
del OSD están en la clase `PlasmaOSD`:

```python
ICON = "input-keyboard"
```

## Cómo funciona

- **Detección:** `XkbGetState()` vía `libX11` (ctypes) cada 75 ms. En Wayland
  se consulta a Xwayland, que Plasma mantiene y sincroniza con el teclado;
  una consulta al servidor X cuesta microsegundos.
- **X11 (chip):** una `Gtk.Window` sin decorar con visual RGBA, icono dibujado
  con Cairo, *override-redirect*, siempre encima, sin foco y con la región de
  entrada X vaciada con `XShapeCombineRectangles` para que los clics la
  atraviesen.
- **Wayland (OSD):** se llama por D-Bus a
  `org.kde.plasmashell /org/kde/osdService org.kde.osdService.showText`. Lo
  dibuja el propio escritorio, así que no hay ventana que colocar, ni foco que
  robar, ni cursor de texto que perder. No es persistente: el OSD se
  desvanece solo, como el del volumen.
- **Posición (X11):** `Gdk.Monitor.get_workarea()`.

### Por qué no un chip también en Wayland

Un cliente Wayland no puede colocar sus ventanas: la posición la decide el
compositor. Además, KWin centra la ventana y le da el foco, con lo que al
pulsar Bloq Mayús el cursor de texto se iba de la ventana activa y se dejaba
de escribir. Para tener un chip anclado en una esquina haría falta la
extensión *layer-shell* (`gtk-layer-shell`), que no viene instalada por
defecto. El OSD nativo consigue el aviso sin añadir dependencias.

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

**Estoy en Wayland y no sale el OSD**

Comprueba que plasmashell responde:

```bash
qdbus6 org.kde.plasmashell /org/kde/osdService \
    org.kde.osdService.showText input-keyboard "prueba"
```

Si ese comando no muestra nada, el problema es de la sesión de Plasma, no de
CapsChip. En una sesión Wayland que no sea KDE Plasma, CapsChip se negará a
arrancar en modo automático.

**Quiero el chip en Wayland**

No es fiable sin `gtk-layer-shell`, y con la ventana actual el compositor la
centra y le da el foco. Si aun así lo fuerzas con `--backend chip`, el aviso
aparecerá en el centro y puede quitarte el cursor de texto.

**No arranca al iniciar sesión**

Comprueba que existe `~/.config/autostart/capschip.desktop` y que la ruta del
`Exec=` es correcta.

## English

CapsChip is a tiny Caps Lock indicator. On X11 it shows a 34 px chip in the
top-right corner while Caps Lock is on; on KDE Plasma/Wayland it uses the
desktop's native OSD through D-Bus, so no window is created, no focus is
stolen and the text cursor stays where you are typing. Single Python file,
GTK 3 + PyGObject, MIT licensed.

## Licencia

[MIT](LICENSE) © 2026 Macehua
