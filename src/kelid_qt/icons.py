"""Qt icons rendered from the inline SVG library in index.html."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .icons_data import LOGO_INNER, PATHS
from .theme import TOKENS


@lru_cache(maxsize=256)
def _render(svg: str, size: int, color: str) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def icon(name: str, color: str | None = None, size: int = 18, stroke: float = 1.8) -> QIcon:
    """Return a stroke icon matching the web icon set."""
    key = name if name.startswith("i-") else f"i-{name}"
    path = PATHS.get(key, PATHS["i-info"])
    color = color or TOKENS["ink"]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke}" '
        f'stroke-linecap="round" stroke-linejoin="round"><path d="{path}"/></svg>'
    )
    return QIcon(_render(svg, size, color))


def accent_icon(name: str, size: int = 18) -> QIcon:
    return icon(name, TOKENS["accent"], size)


def logo_icon(size: int = 34) -> QIcon:
    """Brand mark from the inline SVG logo group."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">{LOGO_INNER}</svg>'
    return QIcon(_render(svg, size, TOKENS["accent"]))
