"""Windows 全局热键（不依赖第三方库，直接调 user32）。

实现方式：独立线程里 ``RegisterHotKey`` + ``GetMessageW`` 消息循环，
命中后通过 Qt 信号回主线程执行动作。注册失败（被别的软件占用）不会让程序崩溃，
只是把失败的组合记进 :attr:`GlobalHotkeys.failed`，由界面降级提示。
"""

from __future__ import annotations

import ctypes
import sys
import threading
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

_MODS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
}

_VK_SPECIAL = {
    "enter": 0x0D, "return": 0x0D, "space": 0x20, "tab": 0x09,
    "esc": 0x1B, "escape": 0x1B, "backspace": 0x08, "delete": 0x2E,
    "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}


def parse_combo(combo: str) -> Optional[Tuple[int, int]]:
    """``"Ctrl+Alt+T"`` → ``(修饰键掩码, 虚拟键码)``；无法识别返回 None。"""
    if not combo or not isinstance(combo, str):
        return None
    mods = 0
    key: Optional[str] = None
    for part in combo.replace(" ", "").split("+"):
        if not part:
            continue
        low = part.lower()
        if low in _MODS:
            mods |= _MODS[low]
        else:
            key = part
    if not key:
        return None

    low = key.lower()
    if low in _VK_SPECIAL:
        return mods, _VK_SPECIAL[low]
    if len(key) == 1 and key.isalpha() and key.isascii():
        return mods, ord(key.upper())
    if len(key) == 1 and key.isdigit():
        return mods, ord(key)
    if low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
        return mods, 0x70 + int(low[1:]) - 1
    return None


class GlobalHotkeys(QObject):
    """注册若干全局热键，命中时发出 ``triggered(action)``。"""

    triggered = Signal(str)

    def __init__(self, mapping: Dict[str, str], parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._combos = dict(mapping or {})
        self.failed: List[str] = []
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._registered: Dict[int, str] = {}
        self._stop = threading.Event()

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if sys.platform != "win32" or not self._combos:
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="ly-hotkeys", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if sys.platform == "win32" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:  # noqa: BLE001 - 退出阶段不再抛错
                pass
        self._thread = None

    # ------------------------------------------------------------------ #
    def _run(self) -> None:  # pragma: no cover - 依赖真实桌面环境
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        user32.GetMessageW.restype = ctypes.c_int

        self._thread_id = int(kernel32.GetCurrentThreadId())
        self.failed.clear()

        hotkey_id = 1
        for action, combo in self._combos.items():
            parsed = parse_combo(combo)
            if parsed is None:
                self.failed.append(f"{action}={combo}")
                continue
            mods, vk = parsed
            if user32.RegisterHotKey(None, hotkey_id, mods | MOD_NOREPEAT, vk):
                self._registered[hotkey_id] = action
            else:
                self.failed.append(f"{action}={combo}")
            hotkey_id += 1

        msg = wintypes.MSG()
        try:
            while not self._stop.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret in (0, -1):
                    break
                if msg.message == WM_HOTKEY:
                    action = self._registered.get(int(msg.wParam))
                    if action:
                        self.triggered.emit(action)
        finally:
            for hid in list(self._registered):
                user32.UnregisterHotKey(None, hid)
            self._registered.clear()
            self._thread_id = None
