"""开发辅助：离屏渲染几种界面状态，用来核对布局与排版。

    python tools/preview.py [输出目录]

产物：<输出目录>/ui-*.png（默认 build/）
不参与打包，也不影响运行。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import ApiConfig, Config, HotkeyConfig, UiConfig  # noqa: E402
from app.ui import main_window as mw_module  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import apply_theme  # noqa: E402

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
]


def ensure_fonts() -> None:
    """某些受限环境枚举不到系统字体，手动注册一份保证预览可读。"""
    if QFontDatabase.families():
        return
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            QFontDatabase.addApplicationFont(path)


class FakeTranslator:
    text = "A desktop-grade translation widget that stays out of your way."

    def translate(self, text: str, source: str = "zh", target: str = "en") -> str:
        return self.text


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 预览不要污染用户目录（state / history 都指向临时文件）
    tmp_dir = Path(tempfile.mkdtemp())
    for name, value in (
        ("user_state_path", tmp_dir / "state.json"),
        ("user_history_path", tmp_dir / "history.json"),
    ):
        mock.patch.object(mw_module, name, return_value=value).start()

    app = QApplication.instance() or QApplication([])
    ensure_fonts()
    apply_theme(app)

    cfg = Config(
        api=ApiConfig(endpoint="https://example.com", api_key="k", model="m"),
        ui=UiConfig(tray=False, always_on_top=True, auto_translate=True),
        hotkeys=HotkeyConfig(enabled=False),
    )
    window = MainWindow(cfg)
    window.translator = FakeTranslator()
    window.resize(470, 366)
    window.show()
    app.processEvents()

    # 1) 空状态
    window.grab().save(str(out_dir / "ui-01-empty.png"))

    # 2) 有译文
    window.source_edit.setPlainText("一款桌面级翻译小工具，安静地待在旁边，随开随用。")
    window._request_translation()  # noqa: SLF001 - 预览脚本
    for _ in range(50):
        app.processEvents()
    window.grab().save(str(out_dir / "ui-02-result.png"))

    # 3) 复制成功反馈
    window._copy_result()  # noqa: SLF001
    app.processEvents()
    window.grab().save(str(out_dir / "ui-03-copied.png"))

    # 4) 错误提示
    window._on_translate_failed(  # noqa: SLF001
        window._req_id, "鉴权失败（HTTP 401）", "api.api_key 不正确或已失效，请核对后重启程序"
    )
    app.processEvents()
    window.grab().save(str(out_dir / "ui-04-error.png"))

    # 5) 互换后的方向
    window._reset_copy_button()  # noqa: SLF001
    window.source_edit.setPlainText("你好，世界")
    window._request_translation()  # noqa: SLF001
    for _ in range(50):
        app.processEvents()
    window._swap()  # noqa: SLF001
    app.processEvents()
    window.grab().save(str(out_dir / "ui-05-swapped.png"))

    # 6) 翻译历史弹层
    samples = [
        ("一款桌面级翻译小工具，安静地待在旁边。", "A desktop translation widget that stays quietly nearby."),
        ("这段代码的时间复杂度是多少？", "What is the time complexity of this code?"),
        ("把这份会议纪要整理成要点。", "Summarize these meeting minutes into bullet points."),
        ("明天下午三点提醒我开会", "Remind me to join the meeting at 3 p.m. tomorrow"),
        ("这个方案的风险在哪里？", "What are the risks of this proposal?"),
    ]
    for source, target in samples:
        window.history.add(source, target)
    window._show_history()  # noqa: SLF001
    app.processEvents()
    window._history_popup.grab().save(str(out_dir / "ui-06-history.png"))

    print(f"预览已输出到 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
