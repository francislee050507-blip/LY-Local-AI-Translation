"""可复用的小控件：图标按钮、输入面板、标题栏。"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import svg_icon
from .theme import COLORS, restyle


class GlyphButton(QPushButton):
    """纯图标按钮：悬停变色，支持 checkable（置顶/自动翻译这类开关）。"""

    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        size: int = 26,
        parent: Optional[QWidget] = None,
        normal: str = COLORS["muted"],
        hover: str = COLORS["text"],
        active: str = COLORS["accent"],
        checkable: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GlyphBtn")
        self._icon_name = icon_name
        self._normal = normal
        self._hover = hover
        self._active = active
        self.setFixedSize(size, size)
        self.setIconSize(QSize(15, 15))
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(checkable)
        if tooltip:
            self.setToolTip(tooltip)
        self._refresh_icon()
        if checkable:
            self.toggled.connect(self._on_toggled)

    def _refresh_icon(self) -> None:
        color = self._active if self.isChecked() else self._normal
        self.setIcon(svg_icon(self._icon_name, color, 15, self._hover))

    def _on_toggled(self, checked: bool) -> None:
        self.setProperty("checked", "true" if checked else "false")
        restyle(self)
        self._refresh_icon()


class Panel(QFrame):
    """带圆角与聚焦高亮的容器，内部放一个文本框。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 8, 10, 8)
        self._layout.setSpacing(0)

    def add_widget(self, widget: QWidget) -> None:
        self._layout.addWidget(widget)

    def add_layout(self, layout) -> None:
        self._layout.addLayout(layout)

    def set_focused(self, focused: bool) -> None:
        self.setProperty("state", "focus" if focused else "")
        restyle(self)


class TitleBar(QWidget):
    """自绘标题栏：负责拖动窗口 + 窗口按钮 + 历史入口。"""

    pin_toggled = Signal(bool)
    minimize_clicked = Signal()
    close_clicked = Signal()
    history_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._drag_offset: Optional[QPoint] = None
        self.setFixedHeight(30)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)

        self.title = QLabel("LY 无感翻译")
        self.title.setObjectName("AppTitle")
        row.addWidget(self.title)
        row.addStretch(1)

        self.history_btn = GlyphButton("history", "翻译历史", size=26)
        self.history_btn.clicked.connect(lambda *_: self.history_clicked.emit())

        self.pin_btn = GlyphButton("pin", "始终置顶（点击切换）", size=26, checkable=True)
        self.pin_btn.setProperty("checked", "false")
        self.pin_btn.toggled.connect(lambda checked: self.pin_toggled.emit(bool(checked)))

        self.min_btn = GlyphButton("minimize", "最小化到托盘", size=26, hover=COLORS["text"])
        self.min_btn.clicked.connect(lambda *_: self.minimize_clicked.emit())

        self.close_btn = GlyphButton(
            "close", "退出程序", size=26, hover=COLORS["err"], active=COLORS["err"]
        )
        self.close_btn.setProperty("close", "true")
        self.close_btn.clicked.connect(lambda *_: self.close_clicked.emit())

        for btn in (self.history_btn, self.pin_btn, self.min_btn, self.close_btn):
            row.addWidget(btn)

    # ---- 拖动 ---------------------------------------------------------- #
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            window = self.window()
            self._drag_offset = (
                event.globalPosition().toPoint() - window.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
