"""翻译历史：最近 N 条记录，落盘到用户目录，重启不丢。

设计取舍
--------
* **只记"停手后"的结果**：自动翻译是边打字边触发的，如果每次成功都记，
  输入一句话会塞进十几条中间结果。所以界面层用"最后一次翻译成功后再等 1.5 秒"
  的定时器来提交，见 ``MainWindow._commit_history``。
* **同源去重 + 置顶**：同样的原文再翻一次不会新增两条，而是把老记录移到最前并更新译文。
* **落盘失败不打扰用户**：历史是锦上添花，写不进去就只在内存里留着。
* 读写都在主线程（翻译回调后提交），不加锁；若将来要跨线程调用，需自行加锁。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_LIMIT = 20
MAX_TEXT_PREVIEW = 4000   # 单条过长（比如贴了一整篇文章）时截断，避免历史文件膨胀


@dataclass
class HistoryItem:
    source_text: str
    target_text: str
    src_lang: str = "zh"
    tgt_lang: str = "en"
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_text": self.source_text,
            "target_text": self.target_text,
            "src_lang": self.src_lang,
            "tgt_lang": self.tgt_lang,
            "ts": self.ts,
        }

    @classmethod
    def from_dict(cls, data: Any) -> Optional["HistoryItem"]:
        if not isinstance(data, dict):
            return None
        source = data.get("source_text")
        target = data.get("target_text")
        if not isinstance(source, str) or not isinstance(target, str):
            return None
        if not source.strip() or not target.strip():
            return None
        src = data.get("src_lang") if data.get("src_lang") in ("zh", "en") else "zh"
        tgt = data.get("tgt_lang") if data.get("tgt_lang") in ("zh", "en") else "en"
        try:
            ts = float(data.get("ts") or 0.0)
        except (TypeError, ValueError):
            ts = 0.0
        return cls(source_text=source, target_text=target, src_lang=src, tgt_lang=tgt, ts=ts)

    @property
    def direction_label(self) -> str:
        return f"{'中文' if self.src_lang == 'zh' else 'English'} → {'中文' if self.tgt_lang == 'zh' else 'English'}"

    @property
    def short_direction(self) -> str:
        """窄空间用的紧凑方向标记，如「中→EN」。"""
        return f"{'中' if self.src_lang == 'zh' else 'EN'}→{'中' if self.tgt_lang == 'zh' else 'EN'}"


class HistoryStore:
    """定长、去重的历史列表。"""

    def __init__(self, path: Optional[Path], limit: int = DEFAULT_LIMIT) -> None:
        self.path = Path(path) if path else None
        self.limit = max(1, int(limit or DEFAULT_LIMIT))
        self._items: List[HistoryItem] = []
        self.load()

    # ------------------------------------------------------------------ #
    def load(self) -> None:
        self._items = []
        if self.path is None:
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return  # 文件不存在 / 损坏：当作空历史，下次写入时自动重建
        entries = raw.get("items") if isinstance(raw, dict) else raw
        if not isinstance(entries, list):
            return
        for entry in entries:
            item = HistoryItem.from_dict(entry)
            if item is not None:
                self._items.append(item)
        self._items.sort(key=lambda i: i.ts, reverse=True)
        del self._items[self.limit:]

    def save(self) -> bool:
        if self.path is None:
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "items": [i.to_dict() for i in self._items]}
            self.path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            return True
        except OSError:
            return False   # 只读目录等情况：内存里仍可用

    # ------------------------------------------------------------------ #
    def add(
        self,
        source_text: str,
        target_text: str,
        src_lang: str = "zh",
        tgt_lang: str = "en",
    ) -> Optional[HistoryItem]:
        """新增一条；同样原文+同方向则合并置顶。返回被记录（或更新）的条目。"""
        source = (source_text or "").strip()
        target = (target_text or "").strip()
        if not source or not target:
            return None
        source = source[:MAX_TEXT_PREVIEW]
        target = target[:MAX_TEXT_PREVIEW]

        for index, item in enumerate(self._items):
            if (
                item.source_text == source
                and item.src_lang == src_lang
                and item.tgt_lang == tgt_lang
            ):
                item.target_text = target
                item.ts = time.time()
                if index != 0:
                    self._items.insert(0, self._items.pop(index))
                self.save()
                return item

        item = HistoryItem(source_text=source, target_text=target,
                           src_lang=src_lang, tgt_lang=tgt_lang)
        self._items.insert(0, item)
        del self._items[self.limit:]
        self.save()
        return item

    def items(self) -> List[HistoryItem]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()
        self.save()

    def __len__(self) -> int:
        return len(self._items)


def is_continuation(previous: str, current: str) -> bool:
    """判断当前文本是不是上一次的"继续编辑"（前缀关系）。

    用于区分两种场景：
    * 边打字边翻译：``你好`` → ``你好世界`` → ``你好世界啊``，算延续，合并成一条；
    * 连翻两句：``早上好`` → ``晚安``，不算延续，先把上一条落库。
    """
    a = (previous or "").strip()
    b = (current or "").strip()
    if not a or not b:
        return False
    return a.startswith(b) or b.startswith(a)


def humanize_time(ts: float, now: Optional[float] = None) -> str:
    """把时间戳变成"刚刚 / 5 分钟前 / 昨天 14:20 / 10-28 14:20"这种好读的形式。"""
    now = time.time() if now is None else now
    delta = max(0.0, now - (ts or 0))
    if delta < 60:
        return "刚刚"
    if delta < 3600:
        return f"{int(delta // 60)} 分钟前"
    if delta < 86400:
        return f"{int(delta // 3600)} 小时前"
    t = time.localtime(ts)
    if delta < 172800:
        return time.strftime("昨天 %H:%M", t)
    return time.strftime("%m-%d %H:%M", t)
