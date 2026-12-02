"""视觉样式：颜色常量 + 全局 QSS。

界面层只引用这里的颜色名，换主题（浅色/深色）时改这一处即可。
"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

COLORS = {
    "card": "#FFFFFF",
    "panel": "#F6F7F9",
    "panel_focus": "#FFFFFF",
    "border": "#E4E7EE",
    "border_focus": "#BFD2FF",
    "text": "#1D2330",
    "text_soft": "#4A5468",
    "muted": "#8A93A6",
    "accent": "#2E6BE6",
    "accent_dark": "#2455C4",
    "accent_soft": "#E9F0FF",
    "ok": "#0E9F6E",
    "ok_soft": "#E9FAF3",
    "err": "#E5484D",
    "err_soft": "#FDECEC",
}

FONT_STACK = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif'

QSS = f"""
* {{
    font-family: {FONT_STACK};
    outline: none;
}}

#Card {{
    background: {COLORS['card']};
    border: 1px solid {COLORS['border']};
    border-radius: 14px;
}}

QLabel#AppTitle {{
    color: {COLORS['text']};
    font-size: 13px;
    font-weight: 600;
}}
QLabel[role="muted"] {{
    color: {COLORS['muted']};
    font-size: 12px;
}}
QLabel#LangTag {{
    color: {COLORS['text_soft']};
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 9px;
    padding: 1px 9px;
    font-size: 12px;
}}
QLabel#LangTag[side="target"] {{
    color: {COLORS['accent']};
    background: {COLORS['accent_soft']};
    border-color: #D3E0FF;
}}
QLabel#Status {{
    color: {COLORS['muted']};
    font-size: 11px;
}}
QLabel#Status[state="busy"] {{ color: {COLORS['accent']}; }}
QLabel#Status[state="ok"] {{ color: {COLORS['ok']}; }}
QLabel#Status[state="error"] {{ color: {COLORS['err']}; }}

QFrame#Panel {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 10px;
}}
QFrame#Panel[state="focus"] {{
    background: {COLORS['panel_focus']};
    border-color: {COLORS['border_focus']};
}}

QPlainTextEdit {{
    background: transparent;
    border: none;
    color: {COLORS['text']};
    font-size: 14px;
    selection-background-color: #CFE0FF;
    selection-color: {COLORS['text']};
}}
QPlainTextEdit[readOnly="true"] {{
    color: {COLORS['text_soft']};
}}

QPushButton {{
    border: none;
    background: transparent;
    padding: 0;
}}
QPushButton#GlyphBtn {{
    background: transparent;
    border-radius: 7px;
}}
QPushButton#GlyphBtn:hover {{ background: #EEF1F6; }}
QPushButton#GlyphBtn:pressed {{ background: #E3E7EF; }}
QPushButton#GlyphBtn[checked="true"] {{
    background: {COLORS['accent_soft']};
}}
QPushButton#GlyphBtn[close="true"]:hover {{ background: {COLORS['err_soft']}; }}

QPushButton#CopyBtn {{
    color: {COLORS['text_soft']};
    background: {COLORS['card']};
    border: 1px solid {COLORS['border']};
    border-radius: 8px;
    padding: 3px 10px 3px 8px;
    font-size: 12px;
}}
QPushButton#CopyBtn:hover {{
    color: {COLORS['accent']};
    border-color: {COLORS['border_focus']};
}}
QPushButton#CopyBtn[state="ok"] {{
    color: {COLORS['ok']};
    background: {COLORS['ok_soft']};
    border-color: #A7E6CC;
}}
QPushButton#CopyBtn[state="warn"] {{
    color: {COLORS['err']};
    background: {COLORS['err_soft']};
    border-color: #F6C3C4;
}}

QPushButton#SwapBtn {{
    background: {COLORS['card']};
    border: 1px solid {COLORS['border']};
    border-radius: 11px;
}}
QPushButton#SwapBtn:hover {{
    border-color: {COLORS['border_focus']};
    background: {COLORS['accent_soft']};
}}

QMenu {{
    background: {COLORS['card']};
    border: 1px solid {COLORS['border']};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: 6px;
    color: {COLORS['text_soft']};
    font-size: 12px;
}}
QMenu::item:selected {{
    background: {COLORS['accent_soft']};
    color: {COLORS['accent']};
}}
QMenu::separator {{
    height: 1px;
    background: {COLORS['border']};
    margin: 4px 6px;
}}

QToolTip {{
    background: #FFFFFF;
    color: {COLORS['text_soft']};
    border: 1px solid {COLORS['border']};
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}}

/* ---------- 滚动条：细一点，别抢视觉 ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #D5DAE4;
    border-radius: 3px;
    min-height: 22px;
}}
QScrollBar::handle:vertical:hover {{ background: #BAC2D0; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

/* ---------- 翻译历史弹层 ---------- */
#HistoryCard {{
    background: {COLORS['card']};
    border: 1px solid {COLORS['border']};
    border-radius: 11px;
}}
#HistoryTitle {{
    color: {COLORS['text']};
    font-size: 12px;
    font-weight: 600;
}}
#HistoryCount, #HistoryTime, #HistoryDir {{
    color: {COLORS['muted']};
    font-size: 10px;
}}
#HistoryEmpty {{
    color: {COLORS['muted']};
    font-size: 12px;
}}
#HistoryRow {{
    border-radius: 7px;
    background: transparent;
}}
#HistoryRow:hover {{ background: {COLORS['accent_soft']}; }}
#HistorySource {{
    color: {COLORS['text']};
    font-size: 12px;
}}
#HistoryTarget {{
    color: {COLORS['muted']};
    font-size: 12px;
}}
#HistoryClear {{
    color: {COLORS['muted']};
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 6px;
}}
#HistoryClear:hover {{
    color: {COLORS['err']};
    background: {COLORS['err_soft']};
}}
#HistoryClear:disabled {{ color: #C3C9D4; }}
QScrollArea#HistoryScroll {{ background: transparent; border: none; }}
#HistoryList {{ background: transparent; }}
"""


def apply_theme(app) -> None:
    """给 QApplication 装上全局样式与基础字体。"""
    from PySide6.QtGui import QFont

    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(13)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(QSS)


def restyle(widget: QWidget) -> None:
    """动态属性变化后刷新样式（Qt 不会自动重算选择器）。"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
