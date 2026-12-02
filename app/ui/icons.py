"""图标：全部用 SVG 字符串现画，不依赖外部资源文件（打包后体积最小）。"""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer

_SVG: Dict[str, str] = {
    # Tabler arrows-exchange
    "swap": '<path d="M7 10h14l-4 -4"/><path d="M17 14h-14l4 4"/>',
    "minimize": '<path d="M5 12h14"/>',
    "close": '<path d="M18 6l-12 12"/><path d="M6 6l12 12"/>',
    "pin": (
        '<path d="M15 4.5l-4 4l-4 1.5l-1.5 1.5l7 7l1.5 -1.5l1.5 -4l4 -4"/>'
        '<path d="M9 15l-4.5 4.5"/><path d="M14.5 4l5.5 5.5"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2"/>'
        '<path d="M5 15v-9a2 2 0 0 1 2 -2h9"/>'
    ),
    "check": '<path d="M5 12.5l4.5 4.5l9.5 -10"/>',
    "trash": '<path d="M4 7h16"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M6 7l1 13h10l1 -13"/><path d="M9 7v-3h6v3"/>',
    "gear": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1 -2.8 2.8l-.1 -.1a1.6 1.6 0 0 0 -1.8 -.3 '
        'a1.6 1.6 0 0 0 -1 1.5v.2a2 2 0 1 1 -4 0v-.1a1.6 1.6 0 0 0 -1 -1.5a1.6 1.6 0 0 0 -1.8 .3l-.1 .1'
        'a2 2 0 1 1 -2.8 -2.8l.1 -.1a1.6 1.6 0 0 0 .3 -1.8a1.6 1.6 0 0 0 -1.5 -1h-.2a2 2 0 1 1 0 -4h.1'
        'a1.6 1.6 0 0 0 1.5 -1a1.6 1.6 0 0 0 -.3 -1.8l-.1 -.1a2 2 0 1 1 2.8 -2.8l.1 .1a1.6 1.6 0 0 0 1.8 .3h.1'
        'a1.6 1.6 0 0 0 1 -1.5v-.2a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5a1.6 1.6 0 0 0 1.8 -.3l.1 -.1'
        'a2 2 0 1 1 2.8 2.8l-.1 .1a1.6 1.6 0 0 0 -.3 1.8v.1a1.6 1.6 0 0 0 1.5 1h.2a2 2 0 1 1 0 4h-.1'
        'a1.6 1.6 0 0 0 -1.5 1z"/>'
    ),
    "hide": '<path d="M3 12s3.5 -6 9 -6s9 6 9 6s-3.5 6 -9 6s-9 -6 -9 -6z"/><circle cx="12" cy="12" r="2.5"/>',
    "power": '<path d="M12 4v8"/><path d="M7.5 7a7 7 0 1 0 9 0"/>',
    # 历史：列表形态，15px 下比"时钟+回溯箭头"更清晰可辨
    "history": (
        '<path d="M9 6.5h11"/><path d="M9 12h11"/><path d="M9 17.5h11"/>'
        '<path d="M4.3 6.5h.9"/><path d="M4.3 12h.9"/><path d="M4.3 17.5h.9"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v4.5l3 1.8"/>',
}


def svg_icon(name: str, color: str = "#6B7280", size: int = 16,
             active_color: str = "") -> QIcon:
    """按需渲染指定颜色的矢量图标（2 倍图，保证高 DPI 下不糊）。

    ``active_color`` 用于鼠标悬停态（QPushButton 悬停时会取 QIcon::Active）。
    """
    normal = _render(name, color, size)
    icon = QIcon()
    if normal is not None:
        icon.addPixmap(normal, QIcon.Normal)
        icon.addPixmap(normal, QIcon.Disabled)
    hover = _render(name, active_color, size) if active_color else None
    if hover is not None:
        icon.addPixmap(hover, QIcon.Active)
        icon.addPixmap(hover, QIcon.Selected)
    return icon


def _render(name: str, color: str, size: int):
    body = _SVG.get(name)
    if not body:
        return None
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def app_icon(size: int = 256) -> QIcon:
    """程序图标：蓝紫渐变圆角方块 + LY 字样，无需 ico 资源即可运行。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#4C8DFF"))
    gradient.setColorAt(1.0, QColor("#2E5BD6"))
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.24, size * 0.24)
    painter.fillPath(path, gradient)

    pen = QPen(QColor(255, 255, 255, 235))
    pen.setWidthF(size * 0.055)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    # 一个抽象的「译」意象：两条交互箭头
    painter.drawLine(int(size * 0.30), int(size * 0.40), int(size * 0.70), int(size * 0.40))
    painter.drawLine(int(size * 0.70), int(size * 0.62), int(size * 0.30), int(size * 0.62))

    font = QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(int(size * 0.20))
    painter.setFont(font)
    painter.setPen(QColor(255, 255, 255))
    painter.drawText(QRectF(0, size * 0.02, size, size), Qt.AlignHCenter | Qt.AlignBottom, "LY")
    painter.end()
    pixmap.setDevicePixelRatio(1.0)
    return QIcon(pixmap)
