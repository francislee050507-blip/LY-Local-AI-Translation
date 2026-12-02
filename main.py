"""LY无感翻译 启动入口。

用法：
    python main.py                 # 使用自动发现的配置
    python main.py --config a.json # 指定配置文件
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from PySide6.QtWidgets import QApplication

from app import __version__
from app.config import APP_NAME, APP_TITLE, load_config
from app.single_instance import SingleInstance
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="LY无感翻译", description="轻量中英互译桌面小工具")
    parser.add_argument("--config", default=None, help="指定 config.json 路径")
    parser.add_argument("--version", action="version", version=f"{APP_TITLE} {__version__}")
    parser.add_argument("--allow-multi", action="store_true", help="允许多开（调试用）")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    raw = list(sys.argv if argv is None else argv)
    args = build_parser().parse_args(raw[1:])

    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName("LY")
    app = QApplication(raw)
    app.setQuitOnLastWindowClosed(False)   # 关掉窗口后托盘 / 热键还要常驻

    guard = None
    if not args.allow_multi:
        try:
            guard = SingleInstance()
            if not guard.try_start():
                return 0  # 已有实例在跑，刚才已经把它唤起了
        except Exception:  # noqa: BLE001 - 单实例失败不影响主功能
            guard = None

    apply_theme(app)
    config = load_config(args.config)
    window = MainWindow(config)

    if guard is not None:
        guard.activated.connect(window.reveal)

    window.show()
    window.raise_()
    window.activateWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
