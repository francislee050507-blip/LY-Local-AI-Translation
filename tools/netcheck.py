"""接口连通性自检：不打开界面，直接跑一次真实翻译请求。

    python tools/netcheck.py                    # 用当前生效的配置
    python tools/netcheck.py --config a.json    # 指定配置文件
    LY_API_KEY=sk-xxx python tools/netcheck.py  # 临时换 key

常见返回：
    [auth]     鉴权失败 → key 不对 / 过期
    [network]  连不上   → 网络、代理、域名
    [timeout]  超时     → 调大 api.timeout
    [empty]    空译文   → 模型或提示词异常
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import load_config  # noqa: E402
from app.translator import TranslateError, Translator  # noqa: E402


def mask(key: str) -> str:
    if not key:
        return "(空)"
    return key[:4] + "*" * max(0, len(key) - 8) + key[-4:] if len(key) > 8 else "*" * len(key)


def main() -> int:
    parser = argparse.ArgumentParser(description="LY无感翻译 接口自检")
    parser.add_argument("--config", default=None)
    parser.add_argument("--text", default="你好，这是一次接口连通性测试。")
    parser.add_argument("--to", default="en", choices=["zh", "en"])
    args = parser.parse_args()

    cfg = load_config(args.config)
    print("配置文件：", cfg.path or "(未找到，使用内置默认值)")
    print("provider：", cfg.api.provider)
    print("endpoint：", cfg.api.endpoint or "(空)")
    print("model   ：", cfg.api.model or "(空)")
    print("api_key ：", mask(cfg.api.api_key))
    print("timeout ：", f"{cfg.api.timeout:g}s  retries={cfg.api.retries}")
    for warning in cfg.warnings:
        print("警告    ：", warning)
    print("-" * 52)

    source = "zh" if args.to == "en" else "en"
    print(f"原文（{source}）：{args.text}")
    try:
        result = Translator(cfg.api).translate(args.text, source, args.to)
    except TranslateError as exc:
        print(f"[{exc.code}] {exc.message}")
        if exc.hint:
            print("建议：", exc.hint)
        return 2
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        print("未预期错误：", exc)
        return 3

    print(f"译文（{args.to}）：{result}")
    print("-" * 52)
    print("接口可用 ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
