"""打包脚本：把项目做成单个免安装 exe。

    python build.py              # 单文件（发布用，体积最小）
    python build.py --onedir     # 目录版（启动更快，便于排查）
    python build.py --console    # 保留控制台，方便看报错

产物：dist/LY无感翻译.exe
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ICON_PATH = ASSETS / "app.ico"

APP_EXE_NAME = "LY无感翻译"

# 用不到的大模块排除掉，能明显减体积（删掉的都是没被 import 的）
EXCLUDES = [
    "tkinter",
    "unittest",
    "pydoc_data",
    "test",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtTest",
    "PySide6.QtSql",
    "PySide6.QtDBus",
    "PySide6.QtOpenGL",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvgWidgets",
    "PySide6.QtHelp",
    "PySide6.QtXml",
]


def _qimage_to_png(image) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def make_ico(target: Path = ICON_PATH) -> Path:
    """用程序图标现场生成多尺寸 ico，免去手工维护二进制资源。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT))

    from PySide6.QtGui import QGuiApplication

    from app.ui.icons import app_icon

    _app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 - 需要 app 才能渲染字体
    icon = app_icon(256)
    sizes = [16, 32, 48, 64, 128, 256]
    images = []
    for size in sizes:
        pixmap = icon.pixmap(size, size)
        images.append((size, _qimage_to_png(pixmap.toImage())))

    header = struct.pack("<HHH", 0, 1, len(images))
    entries = b""
    payload = b""
    offset = 6 + 16 * len(images)
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack(
            "<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(payload)
        )
        payload += png

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(header + entries + payload)
    print(f"[icon] 已生成 {target.relative_to(ROOT)}（{len(sizes)} 个尺寸）")
    return target


def build(onefile: bool = True, console: bool = False) -> Path:
    import PyInstaller.__main__

    if not ICON_PATH.exists():
        make_ico()

    args = [
        str(ROOT / "main.py"),
        "--noconfirm",
        "--clean",
        "--name", APP_EXE_NAME,
        "--icon", str(ICON_PATH),
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--windowed" if not console else "--console",
        "--onefile" if onefile else "--onedir",
    ]
    for module in EXCLUDES:
        args += ["--exclude-module", module]

    print("[build] pyinstaller " + " ".join(args[:6]) + " ...")
    PyInstaller.__main__.run(args)

    exe = ROOT / "dist" / (APP_EXE_NAME + ".exe")
    if exe.exists():
        print(f"[build] 完成：{exe}（{exe.stat().st_size / 1024 / 1024:.1f} MB）")
    return exe


def main() -> int:
    parser = argparse.ArgumentParser(description="打包 LY无感翻译")
    parser.add_argument("--onedir", action="store_true", help="输出目录版（启动更快）")
    parser.add_argument("--console", action="store_true", help="保留控制台窗口，便于看报错")
    parser.add_argument("--icon-only", action="store_true", help="只生成 ico 资源")
    args = parser.parse_args()

    make_ico()
    if args.icon_only:
        return 0
    build(onefile=not args.onedir, console=args.console)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
