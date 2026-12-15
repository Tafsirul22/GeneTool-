"""Authored line-icon set for GeneTool.

The interface used emoji as iconography, which renders in a different style on
every machine, ignores the theme, and reads as decoration rather than as
controls. These are drawn on a 24x24 grid in one consistent stroke weight and
are tinted from the active theme tokens, so they behave like the rest of the
interface in both light and dark.

Usage::

    from genetool.gui.icons import icon, icon_button

    btn = icon_button("Browse Local FASTA...", "folder")
    lbl.setPixmap(icon("warning", role="warning").pixmap(16, 16))
"""

from __future__ import annotations

import functools
import weakref

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton

__all__ = ["ICON_NAMES", "icon", "icon_button", "retint_all", "set_icon_text", "tab_icon"]

# Stroke geometry on a 24x24 grid. Single weight, round caps, no fills except
# where a shape reads better solid (the play triangle, the status dot).
_PATHS: dict[str, str] = {
    "home": "M3 10.5 12 3l9 7.5M5.5 9.5V20h13V9.5M9.5 20v-6h5v6",
    "download": "M12 3v11m0 0 4-4m-4 4-4-4M4 17v2.5h16V17",
    "upload": "M12 14.5V3.5m0 0 4 4m-4-4-4 4M4 17v2.5h16V17",
    "library": "M4 4h4v16H4zM10 4h4v16h-4zM16.5 4.8l3.6 1 .4 14.6-4-1z",
    "folder": "M3 6.5h6l2 2.5h10V19H3zM3 6.5V19",
    "file": "M6 3h8l4 4v14H6zM14 3v4h4",
    "dna": "M8 3c0 5 8 5 8 10s-8 5-8 10M16 3c0 5-8 5-8 10s8 5 8 10M9.2 7h5.6M8.4 11h7.2M9.2 17h5.6",
    "align": "M4 6h16M4 10h10M4 14h16M4 18h7",
    "tree": "M12 3v5M12 8 7 12v9M12 8l5 4v9M7 12H4M17 12h3",
    "microscope": "M9 18h8M6 21h13M11 4h3l1 7h-5zM12.5 11a5 5 0 0 1 3.8 8.2M9 14.5h4",
    "target": "M12 4.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    "flask": "M9.5 3h5M10.5 3v6.5L5.5 19a1.6 1.6 0 0 0 1.4 2.3h10.2A1.6 1.6 0 0 0 18.5 19l-5-9.5V3M8 14h8",
    "pencil": "M4 20h4L19.3 8.7a2 2 0 0 0 0-2.8l-1.2-1.2a2 2 0 0 0-2.8 0L4 16z",
    "clipboard": "M9 4h6v3H9zM9 5.5H6.5V21h11V5.5H15M9 11h6M9 15h4",
    "save": "M5 4h11l3 3v13H5zM8 4v6h7V4M8 20v-6h8v6",
    "chart": "M4 20V4M4 20h16M8 20v-6M12.5 20V9M17 20v-9",
    "settings": "M12 9.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 0 0 0-5.6zM19.3 14.4l1.5 1.1-1.8 3.1-1.8-.6a7.3 7.3 0 0 1-1.7 1l-.3 1.9h-3.6l-.3-1.9a7.3 7.3 0 0 1-1.7-1l-1.8.6-1.8-3.1 1.5-1.1a7.3 7.3 0 0 1 0-2l-1.5-1.1L6 8.2l1.8.6a7.3 7.3 0 0 1 1.7-1l.3-1.9h3.6l.3 1.9a7.3 7.3 0 0 1 1.7 1l1.8-.6 1.8 3.1-1.5 1.1a7.3 7.3 0 0 1 0 2z",
    "search": "M11 4.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.8 15.8 20 20",
    "globe": "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM3.5 12h17M12 3.5c2.2 2.3 3.3 5.2 3.3 8.5S14.2 18.2 12 20.5c-2.2-2.3-3.3-5.2-3.3-8.5S9.8 5.8 12 3.5z",
    "refresh": "M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5",
    "bolt": "M13.5 3 5.5 13.5h5L10 21l8.5-10.5h-5z",
    "play": "M8 5.5 18.5 12 8 18.5z",
    "pause": "M9 5v14M15 5v14",
    "stop": "M6.5 6.5h11v11h-11z",
    "check": "M5 12.5 9.5 17 19 7",
    "close": "M6 6l12 12M18 6 6 18",
    "warning": "M12 4 2.8 20h18.4zM12 10v4.5M12 17.4v.2",
    "error": "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM9 9l6 6M15 9l-6 6",
    "success": "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM8 12.3l2.8 2.7L16 9.5",
    "info": "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 11v5.5M12 7.6v.2",
    "help": "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM9.6 9.6a2.5 2.5 0 1 1 3.3 2.4c-.6.2-.9.8-.9 1.4v.6M12 16.8v.2",
    "users": "M9 11a3.2 3.2 0 1 0 0-6.4A3.2 3.2 0 0 0 9 11zM3.5 20v-1.4A4.6 4.6 0 0 1 8.1 14h1.8a4.6 4.6 0 0 1 4.6 4.6V20M16 4.9a3.2 3.2 0 0 1 0 6.2M17 14.2a4.6 4.6 0 0 1 3.5 4.4V20",
    "bulb": "M9 17h6M10 20h4M12 3.5a5.5 5.5 0 0 0-3.3 9.9c.5.4.8 1 .8 1.6h5a2 2 0 0 1 .8-1.6A5.5 5.5 0 0 0 12 3.5z",
    "sparkle": "M12 3.5 13.8 9l5.7 1.8-5.7 1.8L12 18.5l-1.8-5.9L4.5 10.8 10.2 9zM18.5 16.5l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z",
    "shuffle": "M4 7h3.5l9 10H20M4 17h3.5l2.6-2.9M14 8.9 16.5 7H20M17.5 4.2 20.5 7l-3 2.8M17.5 14.2l3 2.8-3 2.8",
    "timer": "M12 7.5a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM12 10.8v3.7l2.4 1.6M9.5 3h5M19 7l-1.6-1.6",
    "chevron-down": "M6.5 9.5 12 15l5.5-5.5",
    "chevron-right": "M9.5 6 15 11.5 9.5 17",
    "arrow-left": "M19 12H5m0 0 5.5-5.5M5 12l5.5 5.5",
    "arrow-right": "M5 12h14m0 0-5.5-5.5M19 12l-5.5 5.5",
    "arrows-h": "M3.5 12h17M7 8.5 3.5 12 7 15.5M17 8.5l3.5 3.5-3.5 3.5",
    "square": "M4.5 4.5h15v15h-15z",
    "eraser": "M13 4.5 20 11.5 12.5 19H6.5L3.5 16zM8.5 9 15 15.5",
    "dot": "M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
}

ICON_NAMES = tuple(sorted(_PATHS))

# Icons that read better filled than stroked.
_FILLED = {"play", "stop", "dot"}

_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
    'fill="{fill}" stroke="{stroke}" stroke-width="{width}" '
    'stroke-linecap="round" stroke-linejoin="round">'
    '<path d="{path}"/></svg>'
)


def _resolve(role: str) -> str:
    """Looks the role's colour up in the active theme, so icons follow it."""
    from genetool.gui.theme import active_tokens

    tokens = active_tokens()
    key = {
        "default": "TEXT_SECONDARY",
        "strong": "TEXT_PRIMARY",
        "brand": "TEXT_BRAND",
        "on-dark": "TEXT_ON_DARK",
        "muted": "TEXT_MUTED",
        "success": "STATUS_SUCCESS",
        "warning": "STATUS_WARNING",
        "error": "STATUS_ERROR",
    }.get(role, "TEXT_SECONDARY")
    return tokens.get(key, "#333333")


@functools.lru_cache(maxsize=512)
def _render(name: str, color: str, size: int, width: float) -> QIcon:
    path = _PATHS.get(name)
    if path is None:
        return QIcon()
    filled = name in _FILLED
    svg = _SVG.format(
        path=path,
        fill=color if filled else "none",
        stroke=color,
        width=0 if filled else width,
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


def icon(name: str, *, role: str = "default", size: int = 32, width: float = 1.7) -> QIcon:
    """Returns a themed icon. Rendered at 32px so it stays crisp when scaled."""
    return _render(name, _resolve(role), size, width)


_TRACKED: list = []

# A button's icon is drawn in the button's own text colour. The stylesheet
# already guarantees that text contrasts with the button's background, so the
# icon inherits that guarantee across object names, fills and themes. Choosing
# a tint by hand per button got it wrong 31 times: white icons on near-white
# buttons, green icons on green ones.
_ICON_NAME = "gtIconName"
_ICON_COLOR = "gtIconColor"


def _follow_text(button) -> None:
    name = button.property(_ICON_NAME)
    if not name:
        return
    color = button.palette().color(QPalette.ColorRole.ButtonText).name()
    if button.property(_ICON_COLOR) == color:
        return
    button.setProperty(_ICON_COLOR, color)
    button.setIcon(_render(name, color, 32, 1.7))


class _TextColourFollower(QObject):
    """Re-tints a button's icon whenever Qt re-styles the button."""

    _EVENTS = (QEvent.Type.Polish, QEvent.Type.StyleChange, QEvent.Type.PaletteChange, QEvent.Type.Show)

    def eventFilter(self, obj, event):  # noqa: N802 - Qt's name
        if event.type() in self._EVENTS:
            try:
                _follow_text(obj)
            except RuntimeError:
                pass
        return False


_FOLLOWER: "_TextColourFollower | None" = None


def _follower() -> _TextColourFollower:
    global _FOLLOWER
    if _FOLLOWER is None:
        _FOLLOWER = _TextColourFollower()
    return _FOLLOWER


def icon_button(
    text: str,
    name: str,
    *,
    role: str = "default",
    icon_size: int = 16,
    parent=None,
) -> QPushButton:
    """A button that carries a real icon, drawn in the button's text colour.

    ``role`` only tints the icon until the button is first styled; after that
    the icon always matches the text the stylesheet gives the button.
    """
    button = QPushButton(text, parent)
    button.setIcon(icon(name, role=role))
    button.setIconSize(QSize(icon_size, icon_size))
    button.setProperty(_ICON_NAME, name)
    button.installEventFilter(_follower())
    _TRACKED.append((weakref.ref(button), name, role))
    return button


def tab_icon(tabs, index: int, name: str, *, role: str = "default") -> None:
    """Sets a tab's icon and keeps it following the theme."""
    tabs.setTabIcon(index, icon(name, role=role))
    _TRACKED.append((weakref.ref(tabs), name, role, index))


def retint_all() -> None:
    """Re-renders every tracked icon against the theme that is now active.

    Icons are rasterised once, so without this they keep the colour of
    whichever theme happened to be live when the widget was built.
    """
    global _TRACKED
    _render.cache_clear()
    alive = []
    for entry in _TRACKED:
        ref, name, role = entry[0], entry[1], entry[2]
        widget = ref()
        if widget is None:
            continue
        alive.append(entry)
        try:
            if len(entry) == 4:
                widget.setTabIcon(entry[3], icon(name, role=role))
            elif widget.property(_ICON_NAME):
                widget.setProperty(_ICON_COLOR, None)
                _follow_text(widget)
            else:
                widget.setIcon(icon(name, role=role))
        except RuntimeError:
            pass
    _TRACKED = alive

    global _TRACKED_LABELS
    live_labels = []
    for ref, name, token, size in _TRACKED_LABELS:
        label = ref()
        if label is None:
            continue
        live_labels.append((ref, name, token, size))
        try:
            _paint_icon_label(label, name, token, size)
        except RuntimeError:
            pass
    _TRACKED_LABELS = live_labels


_TRACKED_LABELS: list = []


def icon_label(name: str, token: str, size: int = 20):
    """A QLabel holding an icon drawn in the colour of a named theme token.

    Buttons take their icon colour from their text, but a bare pixmap has no
    text to follow, so the label is registered here and repainted whenever the
    theme changes.
    """
    from PySide6.QtWidgets import QLabel

    label = QLabel()
    label.setStyleSheet("background: transparent;")
    _TRACKED_LABELS.append((weakref.ref(label), name, token, size))
    _paint_icon_label(label, name, token, size)
    return label


def _paint_icon_label(label, name: str, token: str, size: int) -> None:
    from genetool.gui.theme import active_tokens

    colour = active_tokens().get(token, "#333333")
    label.setPixmap(_render(name, colour, 32, 1.7).pixmap(size, size))


def set_icon_text(widget, name: str, text: str, *, role: str = "default") -> None:
    """Updates a control's icon and label together, for state changes."""
    widget.setText(text)
    if widget.property(_ICON_NAME):
        widget.setProperty(_ICON_NAME, name)
        widget.setProperty(_ICON_COLOR, None)
        _follow_text(widget)
    else:
        widget.setIcon(icon(name, role=role))
