"""翻译历史弹层：挂在标题栏历史按钮下方的小面板。

用 ``Qt.Popup`` 窗口实现，点击面板外部会自动关闭；内部点条目回填、点清空重建列表。
只负责"显示与选择"，历史数据的增删在 :class:`app.history.HistoryStore` 里。
"""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..history import HistoryItem, humanize_time

POPUP_WIDTH = 344
ROW_HEIGHT = 52
MAX_VISIBLE_ROWS = 5
MARGIN = 10                 # 给阴影留的空间
TEXT_WIDTH = 228            # 单行文本可用宽度（超出省略）
EMPTY_HEIGHT = 64


class _HistoryRow(QFrame):
    """一条历史：上原文、下译文、右侧时间；整行可点。"""

    clicked = Signal(object)

    def __init__(self, item: HistoryItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.item = item
        self.setObjectName("HistoryRow")
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(ROW_HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(
            f"{item.direction_label}\n{item.source_text}\n——\n{item.target_text}"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(9, 6, 9, 6)
        row.setSpacing(8)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.source_label = QLabel()
        self.source_label.setObjectName("HistorySource")
        self.target_label = QLabel()
        self.target_label.setObjectName("HistoryTarget")
        _set_elided(self.source_label, item.source_text)
        _set_elided(self.target_label, item.target_text)
        texts.addWidget(self.source_label)
        texts.addWidget(self.target_label)
        row.addLayout(texts, 1)

        meta = QVBoxLayout()
        meta.setSpacing(2)
        self.time_label = QLabel(humanize_time(item.ts))
        self.time_label.setObjectName("HistoryTime")
        self.time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.dir_label = QLabel(item.short_direction)
        self.dir_label.setObjectName("HistoryDir")
        self.dir_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        meta.addWidget(self.time_label)
        meta.addWidget(self.dir_label)
        row.addLayout(meta, 0)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.item)
            event.accept()
            return
        super().mouseReleaseEvent(event)


def _set_elided(label: QLabel, text: str, width: int = TEXT_WIDTH) -> None:
    """按字体实际度量做省略，中英文混排都不会超出可用宽度。"""
    flat = (text or "").replace("\n", " ").strip()
    label.ensurePolished()                      # 先让 QSS 字体生效，度量才准
    metrics = label.fontMetrics()
    label.setText(metrics.elidedText(flat, Qt.ElideRight, width))
    label.setMaximumWidth(width)
    label.setWordWrap(False)


class HistoryPopup(QFrame):
    """历史面板本体。"""

    picked = Signal(object)
    clear_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(POPUP_WIDTH)
        self._rows: List[_HistoryRow] = []
        self._build()

    # ------------------------------------------------------------------ #
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)

        self.card = QFrame(self)
        self.card.setObjectName("HistoryCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(23, 32, 64, 48))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(10, 9, 10, 8)
        inner.setSpacing(6)

        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 2, 0)
        title = QLabel("最近翻译")
        title.setObjectName("HistoryTitle")
        self.count_label = QLabel("")
        self.count_label.setObjectName("HistoryCount")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.count_label)
        inner.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("HistoryScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list_container = QWidget()
        self.list_container.setObjectName("HistoryList")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_container)
        inner.addWidget(self.scroll)

        foot = QHBoxLayout()
        foot.setContentsMargins(2, 0, 2, 0)
        self.clear_btn = QPushButton("清空历史")
        self.clear_btn.setObjectName("HistoryClear")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_requested.emit)
        foot.addStretch(1)
        foot.addWidget(self.clear_btn)
        inner.addLayout(foot)

    # ------------------------------------------------------------------ #
    def set_items(self, items: List[HistoryItem]) -> None:
        while self._rows:
            row = self._rows.pop()
            self.list_layout.removeWidget(row)
            row.deleteLater()

        empty_label = getattr(self, "_empty_label", None)
        if empty_label is not None:
            self.list_layout.removeWidget(empty_label)
            empty_label.deleteLater()
            self._empty_label = None

        self.count_label.setText(f"{len(items)} 条" if items else "")

        if not items:
            self._empty_label = QLabel("还没有翻译记录")
            self._empty_label.setObjectName("HistoryEmpty")
            self._empty_label.setAlignment(Qt.AlignCenter)
            self._empty_label.setFixedHeight(EMPTY_HEIGHT - 20)
            self.list_layout.insertWidget(0, self._empty_label)
            self.scroll.setFixedHeight(EMPTY_HEIGHT - 20)
            self.clear_btn.setEnabled(False)
            self.adjustSize()
            return

        self.clear_btn.setEnabled(True)
        for index, item in enumerate(items):
            row = _HistoryRow(item, self.list_container)
            row.clicked.connect(self._on_row_clicked)
            self.list_layout.insertWidget(index, row)
            self._rows.append(row)

        visible = min(len(items), MAX_VISIBLE_ROWS)
        # 留 4px 余量，避免内容刚好等高时 QScrollArea 冒出滚动条
        self.scroll.setFixedHeight(visible * ROW_HEIGHT + (visible - 1) * 2 + 4)
        self.adjustSize()

    def _on_row_clicked(self, item: HistoryItem) -> None:
        self.picked.emit(item)
        self.hide()

    # ------------------------------------------------------------------ #
    def popup_at(self, anchor: QWidget) -> None:
        self.adjustSize()
        below = anchor.mapToGlobal(QPoint(0, anchor.height() + 2))
        screen = anchor.screen().availableGeometry()
        x = below.x() + anchor.width() - self.width()
        x = max(screen.left() + 4, min(x, screen.right() - self.width() - 4))
        y = below.y()
        if y + self.height() > screen.bottom() - 4:
            above = anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 2
            y = max(screen.top() + 4, above)
        self.move(x, y)
        self.show()
