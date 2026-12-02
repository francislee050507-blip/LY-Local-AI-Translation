"""主窗口：无边框、可置顶、上输入下输出的即时翻译面板。"""

from __future__ import annotations

import json
import os
import time
from typing import Optional

from PySide6.QtCore import (
    QEvent,
    QObject,
    QRect,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizeGrip,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_TITLE, Config, user_config_path, user_history_path, user_state_path
from ..history import HistoryItem, HistoryStore, is_continuation
from ..hotkey import GlobalHotkeys
from ..translator import TranslateError, Translator
from .history_popup import HistoryPopup
from .icons import app_icon, svg_icon
from .theme import COLORS, restyle
from .widgets import GlyphButton, Panel, TitleBar

SHADOW_MARGIN = 16


class _TaskSignals(QObject):
    """QRunnable 不能直接带信号，用一个小 QObject 中转。"""

    done = Signal(int, str, float)
    failed = Signal(int, str, str)


class _TranslateTask(QRunnable):
    def __init__(self, translator: Translator, text: str, source: str,
                 target: str, req_id: int) -> None:
        super().__init__()
        self.translator = translator
        self.text = text
        self.source = source
        self.target = target
        self.req_id = req_id
        self.signals = _TaskSignals()

    def run(self) -> None:  # 在 QThreadPool 的工作线程里执行
        started = time.perf_counter()
        try:
            result = self.translator.translate(self.text, self.source, self.target)
        except TranslateError as exc:
            self.signals.failed.emit(self.req_id, exc.message, exc.hint)
        except Exception as exc:  # noqa: BLE001 - 兜底，绝不让工作线程静默死掉
            self.signals.failed.emit(self.req_id, f"翻译失败：{exc}", "")
        else:
            self.signals.done.emit(self.req_id, result, time.perf_counter() - started)


class MainWindow(QWidget):
    def __init__(self, config: Config, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cfg = config
        self.translator = Translator(config.api)

        self._src_lang = "zh"
        self._tgt_lang = "en"
        self._req_id = 0
        self._always_on_top = bool(config.ui.always_on_top)
        self._hotkeys: Optional[GlobalHotkeys] = None
        self.tray: Optional[QSystemTrayIcon] = None
        self._tray_tip_shown = False

        self.history = HistoryStore(user_history_path(), config.ui.history_limit)
        self._history_popup: Optional[HistoryPopup] = None
        self._pending_history: Optional[HistoryItem] = None
        self._last_request_text = ""

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(config.ui.debounce_ms)
        self._debounce.timeout.connect(self._request_translation)

        # 自动翻译边打字边触发，历史只在"停手 1.5 秒"后提交，避免塞满中间结果
        self._history_timer = QTimer(self)
        self._history_timer.setSingleShot(True)
        self._history_timer.setInterval(1500)
        self._history_timer.timeout.connect(self._commit_history)

        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.timeout.connect(self._reset_copy_button)

        self._setup_window()
        self._build_ui()
        self._bind_events()
        self._restore_state()
        self._setup_tray()
        self._start_hotkeys()
        self._initial_status()

    # ------------------------------------------------------------------ #
    # 窗口
    # ------------------------------------------------------------------ #
    def _setup_window(self) -> None:
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon(256))
        # 无边框：标题栏、拖拽、圆角、阴影全部自己画
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if self._always_on_top:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(self.cfg.ui.width, self.cfg.ui.height)
        self.setMinimumSize(400, 300)
        if self.cfg.ui.opacity < 1.0:
            self.setWindowOpacity(self.cfg.ui.opacity)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)

        self.card = QFrame(self)
        self.card.setObjectName("Card")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(23, 32, 64, 42))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        root = QVBoxLayout(self.card)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        self.title_bar = TitleBar(self.card)
        root.addWidget(self.title_bar)

        root.addLayout(self._build_direction_row())
        root.addWidget(self._build_source_panel(), 3)
        root.addWidget(self._build_target_panel(), 4)
        root.addLayout(self._build_footer())

    def _build_direction_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(1, 0, 1, 0)
        row.setSpacing(6)

        self.src_tag = QLabel("中文")
        self.src_tag.setObjectName("LangTag")

        self.swap_btn = QPushButton()
        self.swap_btn.setObjectName("SwapBtn")
        self.swap_btn.setFixedSize(24, 22)
        self.swap_btn.setIconSize(QSize(15, 15))
        self.swap_btn.setIcon(svg_icon("swap", COLORS["text_soft"], 15, COLORS["accent"]))
        self.swap_btn.setCursor(Qt.PointingHandCursor)
        self.swap_btn.setToolTip("互换语言方向与内容（Ctrl+Shift+S）")

        self.tgt_tag = QLabel("English")
        self.tgt_tag.setObjectName("LangTag")
        self.tgt_tag.setProperty("side", "target")

        self.status = QLabel("就绪")
        self.status.setObjectName("Status")
        self.status.setProperty("state", "")

        row.addWidget(self.src_tag)
        row.addWidget(self.swap_btn)
        row.addWidget(self.tgt_tag)
        row.addStretch(1)
        row.addWidget(self.status)
        return row

    def _build_source_panel(self) -> Panel:
        panel = Panel(self.card)
        self.source_panel = panel
        self.source_edit = QPlainTextEdit()
        self.source_edit.setFrameShape(QFrame.NoFrame)
        self.source_edit.setPlaceholderText("在这里输入中文，停顿后自动翻译…")
        self.source_edit.setTabChangesFocus(True)
        self.source_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.source_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel.add_widget(self.source_edit)
        return panel

    def _build_target_panel(self) -> Panel:
        panel = Panel(self.card)
        self.target_panel = panel

        head = QHBoxLayout()
        head.setContentsMargins(1, 0, 1, 2)
        head.setSpacing(6)
        label = QLabel("译文")
        label.setProperty("role", "muted")

        self.copy_btn = QPushButton("复制")
        self.copy_btn.setObjectName("CopyBtn")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.setIcon(svg_icon("copy", COLORS["text_soft"], 13, COLORS["accent"]))
        self.copy_btn.setIconSize(QSize(13, 13))
        self.copy_btn.setToolTip("复制译文（Ctrl+Shift+C）")
        self.copy_btn.clicked.connect(self._copy_result)

        head.addWidget(label)
        head.addStretch(1)
        head.addWidget(self.copy_btn)
        panel.add_layout(head)

        self.target_edit = QPlainTextEdit()
        self.target_edit.setFrameShape(QFrame.NoFrame)
        self.target_edit.setReadOnly(True)
        self.target_edit.setPlaceholderText("译文会显示在这里")
        self.target_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.target_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel.add_widget(self.target_edit)
        return panel

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(1, 0, 0, 0)
        row.setSpacing(6)

        self.hint = QLabel(self._hint_text())
        self.hint.setProperty("role", "muted")
        self.hint.setWordWrap(False)

        self.count_label = QLabel("0 字")
        self.count_label.setProperty("role", "muted")

        grip = QSizeGrip(self.card)
        grip.setFixedSize(12, 12)

        row.addWidget(self.hint)
        row.addStretch(1)
        row.addWidget(self.count_label)
        row.addWidget(grip)
        return row

    def _hint_text(self) -> str:
        hk = self.cfg.hotkeys
        if hk.enabled and hk.toggle_window:
            return f"{hk.toggle_window} 呼出 · Esc 收起"
        return "Esc 收起窗口"

    # ------------------------------------------------------------------ #
    # 事件绑定
    # ------------------------------------------------------------------ #
    def _bind_events(self) -> None:
        self.source_edit.textChanged.connect(self._on_source_changed)
        self.title_bar.pin_toggled.connect(self._set_always_on_top)
        self.title_bar.minimize_clicked.connect(self._hide_to_tray)
        self.title_bar.close_clicked.connect(self.close)
        self.title_bar.history_clicked.connect(self._show_history)
        self.swap_btn.clicked.connect(self._swap)
        self.source_edit.installEventFilter(self)
        self.target_edit.installEventFilter(self)

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._request_translation)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self._request_translation)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, activated=self._copy_result)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, activated=self._swap)
        QShortcut(QKeySequence("Escape"), self, activated=self._hide_to_tray)

        self.title_bar.pin_btn.setChecked(self._always_on_top)

    def eventFilter(self, obj, event):  # noqa: N802 - Qt 命名
        if event.type() == QEvent.Type.FocusIn:
            if obj is self.source_edit:
                self.source_panel.set_focused(True)
            elif obj is self.target_edit:
                self.target_panel.set_focused(True)
        elif event.type() == QEvent.Type.FocusOut:
            if obj is self.source_edit:
                self.source_panel.set_focused(False)
            elif obj is self.target_edit:
                self.target_panel.set_focused(False)
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ #
    # 翻译
    # ------------------------------------------------------------------ #
    def _on_source_changed(self) -> None:
        text = self.source_edit.toPlainText()
        self.count_label.setText(f"{len(text)} 字")
        if not text.strip():
            self._debounce.stop()
            self._req_id += 1          # 让在途请求的结果失效
            self._commit_history()     # 清空即"这句写完了"，先落库
            self.target_edit.clear()
            self.target_edit.setPlaceholderText("译文会显示在这里")
            self._set_status("就绪", "")
            return
        if self.cfg.ui.auto_translate:
            self._debounce.start(self.cfg.ui.debounce_ms)
            self._set_status("输入中…", "")
        else:
            self._set_status("Ctrl+Enter 翻译", "")

    def _request_translation(self) -> None:
        self._debounce.stop()
        text = self.source_edit.toPlainText().strip()
        if not text:
            self._set_status("就绪", "")
            return
        self._req_id += 1
        rid = self._req_id
        self._last_request_text = text
        self._set_status("翻译中…", "busy")
        task = _TranslateTask(self.translator, text, self._src_lang, self._tgt_lang, rid)
        task.signals.done.connect(self._on_translate_done)
        task.signals.failed.connect(self._on_translate_failed)
        QThreadPool.globalInstance().start(task)

    def _on_translate_done(self, req_id: int, text: str, elapsed: float) -> None:
        if req_id != self._req_id:
            return  # 已经有更新的一次请求，丢弃过期结果
        self.target_edit.setPlaceholderText("译文会显示在这里")
        self.target_edit.setPlainText(text)
        self._set_status(f"完成 · {elapsed:.1f}s", "ok")

        new_item = HistoryItem(
            source_text=self._last_request_text or self.source_edit.toPlainText().strip(),
            target_text=text,
            src_lang=self._src_lang,
            tgt_lang=self._tgt_lang,
        )
        # 不是"继续编辑同一句"（比如连翻两句），先把上一条落库，别让前一句被覆盖
        if self._pending_history is not None and not is_continuation(
            self._pending_history.source_text, new_item.source_text
        ):
            self._commit_history()
        self._pending_history = new_item
        self._history_timer.start()   # 停手 1.5 秒后才落库

    def _on_translate_failed(self, req_id: int, message: str, hint: str) -> None:
        if req_id != self._req_id:
            return
        self.target_edit.clear()
        self.target_edit.setPlaceholderText(hint or "点击重试")
        self._set_status(message, "error")
        self.status.setToolTip(hint or message)

    def _set_status(self, text: str, state: str = "") -> None:
        # 状态区宽度有限，长错误只显示前段，完整内容进 tooltip，避免挤坏布局
        short = text if len(text) <= 20 else text[:19] + "…"
        self.status.setText(short)
        self.status.setProperty("state", state)
        if state == "error":
            self.status.setToolTip(text)
        elif len(text) > 20:
            self.status.setToolTip(text)
        else:
            self.status.setToolTip("")
        restyle(self.status)

    # ------------------------------------------------------------------ #
    # 交互
    # ------------------------------------------------------------------ #
    def _swap(self) -> None:
        self._debounce.stop()
        self._commit_history()                # 内容要换位了，先把这条历史落库
        self._req_id += 1                     # 作废在途请求，避免串味
        src_text = self.source_edit.toPlainText()
        tgt_text = self.target_edit.toPlainText()

        self._src_lang, self._tgt_lang = self._tgt_lang, self._src_lang
        self._update_lang_tags()

        self.source_edit.blockSignals(True)
        self.source_edit.setPlainText(tgt_text)
        self.source_edit.blockSignals(False)
        self.target_edit.setPlainText(src_text)

        self.count_label.setText(f"{len(tgt_text)} 字")
        self._set_status(
            f"已切换为 {self._lang_name(self._src_lang)} → {self._lang_name(self._tgt_lang)}", "ok"
        )
        self.source_edit.setFocus()

    def _update_lang_tags(self) -> None:
        self.src_tag.setText(self._lang_name(self._src_lang))
        self.tgt_tag.setText(self._lang_name(self._tgt_lang))

    @staticmethod
    def _lang_name(lang: str) -> str:
        return "中文" if lang == "zh" else "English"

    def _copy_result(self) -> None:
        text = self.target_edit.toPlainText().strip()
        if not text:
            self._flash_copy("暂无译文", "warn")
            return
        QGuiApplication.clipboard().setText(text)
        self._flash_copy("已复制", "ok")
        self._set_status("已复制到剪贴板", "ok")

    def _flash_copy(self, text: str, state: str) -> None:
        self.copy_btn.setText(text)
        icon_name = "check" if state == "ok" else "copy"
        color = COLORS["ok"] if state == "ok" else COLORS["err"]
        self.copy_btn.setIcon(svg_icon(icon_name, color, 13, color))
        self.copy_btn.setProperty("state", state)
        restyle(self.copy_btn)
        self._copy_timer.start(1500)

    def _reset_copy_button(self) -> None:
        self.copy_btn.setText("复制")
        self.copy_btn.setIcon(svg_icon("copy", COLORS["text_soft"], 13, COLORS["accent"]))
        self.copy_btn.setProperty("state", "")
        restyle(self.copy_btn)

    # ------------------------------------------------------------------ #
    # 翻译历史
    # ------------------------------------------------------------------ #
    def _commit_history(self) -> None:
        """把待提交的那条写进历史（由 1.5 秒定时器 / 清空 / 互换 / 退出时触发）。"""
        self._history_timer.stop()
        item = self._pending_history
        self._pending_history = None
        if item is None:
            return
        item.ts = time.time()
        self.history.add(item.source_text, item.target_text, item.src_lang, item.tgt_lang)

    def _show_history(self) -> None:
        if self._history_popup is None:
            self._history_popup = HistoryPopup(self)
            self._history_popup.picked.connect(self._apply_history_item)
            self._history_popup.clear_requested.connect(self._clear_history)
        self._history_popup.set_items(self.history.items())
        self._history_popup.popup_at(self.title_bar.history_btn)

    def _apply_history_item(self, item: HistoryItem) -> None:
        """点历史条目：方向、原文、译文一起恢复，且不重新触发翻译。"""
        self._debounce.stop()
        self._history_timer.stop()
        self._req_id += 1          # 作废在途请求，避免旧结果覆盖刚恢复的内容
        self._pending_history = None
        self._src_lang, self._tgt_lang = item.src_lang, item.tgt_lang
        self._update_lang_tags()

        self.source_edit.blockSignals(True)
        self.source_edit.setPlainText(item.source_text)
        self.source_edit.blockSignals(False)
        self.target_edit.setPlaceholderText("译文会显示在这里")
        self.target_edit.setPlainText(item.target_text)

        self.count_label.setText(f"{len(item.source_text)} 字")
        self._set_status("已从历史恢复", "ok")
        self.source_edit.setFocus()

    def _clear_history(self) -> None:
        self.history.clear()
        if self._history_popup is not None:
            self._history_popup.set_items([])
        self._set_status("历史已清空", "ok")

    def _set_always_on_top(self, enabled: bool) -> None:
        if enabled == self._always_on_top:
            return
        geometry = self.geometry()
        self._always_on_top = enabled
        self.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
        self.setGeometry(geometry)   # 改窗口标志后位置可能被重置
        self.show()
        self.title_bar.pin_btn.setChecked(enabled)
        self._set_status("已置顶" if enabled else "已取消置顶", "ok")
        self._save_state()

    def _toggle_visible(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
            return
        self.reveal()

    def reveal(self) -> None:
        """显示窗口并聚焦输入框（单实例唤起 / 托盘点击 / 热键共用）。"""
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.source_edit.setFocus()

    def _hide_to_tray(self) -> None:
        self.hide()
        if self.tray is not None and not self._tray_tip_shown:
            self._tray_tip_shown = True
            self.tray.showMessage(
                APP_TITLE, "已收起到托盘，热键可随时呼出。", QSystemTrayIcon.Information, 1500
            )
        self._save_state()

    # ------------------------------------------------------------------ #
    # 托盘 / 热键
    # ------------------------------------------------------------------ #
    def _setup_tray(self) -> None:
        if not self.cfg.ui.tray or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(256), self)
        self.tray.setToolTip(f"{APP_TITLE} · {self.cfg.hotkeys.toggle_window} 呼出")

        menu = QMenu(self)
        show_action = QAction("显示窗口", menu)
        show_action.triggered.connect(self._toggle_visible)

        pin_action = QAction("始终置顶", menu)
        pin_action.setCheckable(True)
        pin_action.setChecked(self._always_on_top)
        pin_action.toggled.connect(self._set_always_on_top)

        config_action = QAction("打开配置文件", menu)
        config_action.triggered.connect(self._open_config)

        quit_action = QAction("退出", menu)
        quit_action.triggered.connect(self.close)

        menu.addAction(show_action)
        menu.addAction(pin_action)
        menu.addSeparator()
        menu.addAction(config_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._toggle_visible()

    def _open_config(self) -> None:
        path = self.cfg.path or user_config_path()
        try:
            os.startfile(str(path))  # noqa: S606 - Windows 打开配置文件
        except OSError:
            self._set_status(f"配置文件：{path}", "error")
            self.status.setToolTip(str(path))

    def _start_hotkeys(self) -> None:
        hk = self.cfg.hotkeys
        if not hk.enabled:
            return
        mapping = {
            "toggle": hk.toggle_window,
            "translate": hk.translate,
            "copy": hk.copy,
        }
        if not any(mapping.values()):
            return
        self._hotkeys = GlobalHotkeys(mapping, self)
        self._hotkeys.triggered.connect(self._on_hotkey)
        self._hotkeys.start()
        QTimer.singleShot(800, self._report_hotkey_failures)

    def _on_hotkey(self, action: str) -> None:
        if action == "toggle":
            self._toggle_visible()
        elif action == "translate":
            if not self.isVisible():
                self.show()
            self._request_translation()
        elif action == "copy":
            self._copy_result()

    def _report_hotkey_failures(self) -> None:
        if self._hotkeys and self._hotkeys.failed:
            names = "、".join(self._hotkeys.failed)
            self._set_status("热键被占用", "error")
            self.status.setToolTip(f"以下热键注册失败，可能被其他软件占用：{names}")

    # ------------------------------------------------------------------ #
    # 状态持久化
    # ------------------------------------------------------------------ #
    def _restore_state(self) -> None:
        try:
            data = json.loads(user_state_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._center_on_screen()
            return
        try:
            width = int(data.get("w", self.cfg.ui.width))
            height = int(data.get("h", self.cfg.ui.height))
            self.resize(width, height)
            x, y = int(data.get("x", 0)), int(data.get("y", 0))
            if self._is_on_screen(x, y, width, height):
                self.move(x, y)
            else:
                self._center_on_screen()
            # 上次退出前的置顶状态优先于配置文件（用户当场改过就该记住）
            if isinstance(data.get("always_on_top"), bool) and data["always_on_top"] != self._always_on_top:
                self._always_on_top = data["always_on_top"]
                self.setWindowFlag(Qt.WindowStaysOnTopHint, self._always_on_top)
                self.title_bar.pin_btn.setChecked(self._always_on_top)
        except (TypeError, ValueError):
            self._center_on_screen()

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(
            area.center().x() - self.width() // 2,
            area.center().y() - self.height() // 2,
        )

    @staticmethod
    def _is_on_screen(x: int, y: int, w: int, h: int) -> bool:
        rect = QRect(x, y, w, h)
        return any(screen.availableGeometry().intersects(rect) for screen in QGuiApplication.screens())

    def _save_state(self) -> None:
        data = {
            "x": self.x(),
            "y": self.y(),
            "w": self.width(),
            "h": self.height(),
            "always_on_top": self._always_on_top,
        }
        try:
            path = user_state_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def _initial_status(self) -> None:
        if not self.cfg.configured:
            self._set_status("未配置接口", "error")
            self.status.setToolTip("点托盘图标 → 打开配置文件，填写 api.endpoint 与 api.api_key")
            self.target_edit.setPlaceholderText("尚未配置翻译接口，填充 config.json 后即可使用")
        elif self.cfg.warnings:
            self._set_status(self.cfg.warnings[0], "error")
            self.status.setToolTip("\n".join(self.cfg.warnings))

    def closeEvent(self, event):  # noqa: N802
        self._commit_history()   # 退出前把最后一条没来得及落库的记录补上
        self._save_state()
        self._debounce.stop()
        if self._hotkeys is not None:
            self._hotkeys.stop()
        # 正在翻译时点 ×：先丢掉排队任务、给在跑的任务一点收尾时间，
        # 避免工作线程还在回调已销毁的控件。最多等 0.8 秒，不让退出变卡。
        pool = QThreadPool.globalInstance()
        pool.clear()
        pool.waitForDone(800)
        if self.tray is not None:
            self.tray.hide()
        super().closeEvent(event)
        app = QApplication.instance()
        if app is not None:
            app.quit()
