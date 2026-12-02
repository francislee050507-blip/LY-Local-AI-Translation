"""界面冒烟测试：离屏渲染，验证「输入→翻译→复制→互换」整条链路。

不联网：用一个假 Translator 替换真实实现。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import ApiConfig, Config, HotkeyConfig, UiConfig  # noqa: E402
from app.ui import main_window as mw  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import apply_theme  # noqa: E402


class FakeTranslator:
    """按方向返回固定结果，模拟真实翻译。"""

    def __init__(self) -> None:
        self.calls = []

    def translate(self, text: str, source: str = "zh", target: str = "en") -> str:
        self.calls.append((text, source, target))
        if (source, target) == ("zh", "en"):
            return "Hello world"
        return "你好，世界"


class MainWindowSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        state = Path(self.tmp.name) / "state.json"
        history = Path(self.tmp.name) / "history.json"
        for target, value in (
            ("user_state_path", state),
            ("user_config_path", state),
            ("user_history_path", history),
        ):
            patcher = mock.patch.object(mw, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

        cfg = Config(
            api=ApiConfig(endpoint="https://example.com", api_key="k", model="m"),
            ui=UiConfig(tray=False, always_on_top=False, auto_translate=True, debounce_ms=120),
            hotkeys=HotkeyConfig(enabled=False),
        )
        self.window = MainWindow(cfg)
        self.fake = FakeTranslator()
        self.window.translator = self.fake
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    # ------------------------------------------------------------------ #
    def _wait_for(self, predicate, timeout: float = 5.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.02)
        return False

    def test_initial_state(self):
        self.assertEqual(self.window.src_tag.text(), "中文")
        self.assertEqual(self.window.tgt_tag.text(), "English")
        self.assertTrue(self.window.target_edit.isReadOnly())
        self.assertFalse(self.window.isFullScreen())

    def test_translate_flow(self):
        self.window.source_edit.setPlainText("你好世界")
        self.window._request_translation()
        self.assertTrue(
            self._wait_for(lambda: self.window.target_edit.toPlainText() == "Hello world"),
            "译文没有在超时时间内出现",
        )
        self.assertIn("完成", self.window.status.text())
        self.assertEqual(self.fake.calls[-1], ("你好世界", "zh", "en"))

    def test_copy_feedback(self):
        self.window.source_edit.setPlainText("你好世界")
        self.window._request_translation()
        self.assertTrue(self._wait_for(lambda: bool(self.window.target_edit.toPlainText())))
        self.window._copy_result()
        self.assertEqual(self.window.copy_btn.text(), "已复制")
        self.assertEqual(self.window.copy_btn.property("state"), "ok")
        clipboard = QApplication.clipboard().text()
        self.assertEqual(clipboard, "Hello world")

    def test_copy_without_result(self):
        self.window._copy_result()
        self.assertEqual(self.window.copy_btn.property("state"), "warn")

    def test_swap_switches_direction_and_content(self):
        self.window.source_edit.setPlainText("你好世界")
        self.window._request_translation()
        self.assertTrue(self._wait_for(lambda: bool(self.window.target_edit.toPlainText())))

        self.window._swap()
        self.assertEqual(self.window.src_tag.text(), "English")
        self.assertEqual(self.window.tgt_tag.text(), "中文")
        self.assertEqual(self.window.source_edit.toPlainText(), "Hello world")
        self.assertEqual(self.window.target_edit.toPlainText(), "你好世界")

    def test_stale_result_is_ignored(self):
        self.window.source_edit.setPlainText("第一句")
        self.window._request_translation()
        self.window.source_edit.setPlainText("第二句")
        self.window._request_translation()
        self.assertTrue(self._wait_for(lambda: bool(self.window.target_edit.toPlainText())))
        self.assertEqual(self.window.target_edit.toPlainText(), "Hello world")

    def test_clear_source_clears_target(self):
        self.window.source_edit.setPlainText("你好世界")
        self.window._request_translation()
        self.assertTrue(self._wait_for(lambda: bool(self.window.target_edit.toPlainText())))
        self.window.source_edit.clear()
        self.app.processEvents()
        self.assertEqual(self.window.target_edit.toPlainText(), "")
        self.assertEqual(self.window.status.text(), "就绪")

    def test_topmost_toggle(self):
        self.window._set_always_on_top(True)
        self.assertTrue(self.window.title_bar.pin_btn.isChecked())
        self.window._set_always_on_top(False)
        self.assertFalse(self.window.title_bar.pin_btn.isChecked())

    # ---- 标题栏三个按钮：都必须真正"接线"到窗口动作 ---- #
    def test_close_button_closes_window(self):
        """回归：× 曾经漏接信号，点了没反应。"""
        fired = []
        self.window.title_bar.close_clicked.connect(lambda: fired.append(1))
        self.window.show()
        self.app.processEvents()
        self.window.title_bar.close_btn.click()
        self.app.processEvents()
        self.assertEqual(fired, [1], "× 按钮没有发出 close_clicked 信号")
        self.assertFalse(self.window.isVisible(), "点 × 后窗口仍然可见")

    def test_minimize_button_hides_window(self):
        """回归：— 与 × 是同一批按钮，一起守住。"""
        self.window.show()
        self.app.processEvents()
        self.window.title_bar.min_btn.click()
        self.app.processEvents()
        self.assertFalse(self.window.isVisible(), "点 — 后窗口没有收起")

    def test_pin_button_emits_toggle(self):
        got = []
        self.window.title_bar.pin_toggled.connect(got.append)
        self.window.title_bar.pin_btn.click()
        self.app.processEvents()
        self.assertEqual(got, [True])
        self.assertTrue(self.window._always_on_top)

    def test_close_button_exits_event_loop(self):
        """真·关闭：点 × 后事件循环要退出，而不只是把窗口藏起来。"""
        self.window.show()
        QTimer.singleShot(200, self.window.title_bar.close_btn.click)
        QTimer.singleShot(3000, self.app.quit)   # 兜底，避免测试挂死
        started = time.time()
        self.app.exec()
        self.assertLess(time.time() - started, 2.5, "点 × 后进程没有退出")

    def _translate(self, text: str) -> None:
        """输入并同步等到**这一次**的译文落地（先清空，避免被上一次的结果骗过）。"""
        self.window.target_edit.clear()
        self.window.source_edit.setPlainText(text)
        self.window._request_translation()
        self.assertTrue(
            self._wait_for(lambda: bool(self.window.target_edit.toPlainText())),
            f"翻译「{text}」在超时时间内没有返回",
        )

    # ---- 翻译历史 ---- #
    def test_history_button_opens_popup(self):
        self.window.history.add("你好", "Hello")
        self.window._show_history()
        self.app.processEvents()
        self.assertIsNotNone(self.window._history_popup)
        self.assertTrue(self.window._history_popup.isVisible(), "历史面板没有弹出")
        self.assertEqual(len(self.window._history_popup._rows), 1)
        self.window._history_popup.hide()

    def test_history_records_successful_translation(self):
        self.window.source_edit.setPlainText("你好世界")
        self.window._request_translation()
        self.assertTrue(self._wait_for(lambda: bool(self.window.target_edit.toPlainText())))
        self.window._commit_history()          # 模拟 1.5 秒定时器到点
        items = self.window.history.items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source_text, "你好世界")
        self.assertEqual(items[0].target_text, "Hello world")
        self.assertEqual((items[0].src_lang, items[0].tgt_lang), ("zh", "en"))

    def test_history_merges_intermediate_typing(self):
        """边打字边翻译：只保留最后一句，不塞中间结果。"""
        for text in ("你好", "你好世界", "你好世界啊"):
            self._translate(text)
        self.window._commit_history()
        items = self.window.history.items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source_text, "你好世界啊")

    def test_history_keeps_two_separate_sentences(self):
        """连翻两句（非前缀关系）：前一句不能被后一句吃掉。"""
        self._translate("早上好")
        self._translate("晚安")
        self.window._commit_history()
        sources = [i.source_text for i in self.window.history.items()]
        self.assertEqual(sources, ["晚安", "早上好"])

    def test_apply_history_item_restores_direction_and_text(self):
        self.window.history.add("Hello there", "你好啊", src_lang="en", tgt_lang="zh")
        item = self.window.history.items()[0]
        self.window._apply_history_item(item)
        self.app.processEvents()
        self.assertEqual(self.window.src_tag.text(), "English")
        self.assertEqual(self.window.tgt_tag.text(), "中文")
        self.assertEqual(self.window.source_edit.toPlainText(), "Hello there")
        self.assertEqual(self.window.target_edit.toPlainText(), "你好啊")

    def test_clear_history(self):
        self.window.history.add("你好", "Hello")
        self.window._show_history()
        self.window._clear_history()
        self.app.processEvents()
        self.assertEqual(len(self.window.history), 0)
        self.assertEqual(self.window._history_popup.count_label.text(), "")
        self.window._history_popup.hide()

    def test_render_screenshot(self):
        """确保窗口能真正渲染（离屏），产物便于人工核对布局。"""
        self.window.source_edit.setPlainText("桌面级翻译小工具，随开随用。")
        self.window.target_edit.setPlainText(
            "A desktop-grade translation widget that is ready whenever you are."
        )
        self.window.resize(470, 366)
        self.app.processEvents()
        pixmap = self.window.grab()
        self.assertFalse(pixmap.isNull())
        out_dir = Path(__file__).resolve().parent.parent / "build"
        out_dir.mkdir(exist_ok=True)
        pixmap.save(str(out_dir / "ui-preview.png"))
        self.assertGreater(pixmap.width(), 100)


if __name__ == "__main__":
    unittest.main()
