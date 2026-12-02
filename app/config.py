"""配置加载与校验。

设计要点
--------
* 接口地址、模型、鉴权信息全部来自配置文件 / 环境变量，代码里只留默认值兜底；
* 配置文件查找顺序（后者覆盖前者，越靠后优先级越高）：

  1. 内置默认值
  2. ``<程序目录>/config.json``      —— 绿色版：跟 exe 放在一起
  3. ``%APPDATA%/LY无感翻译/config.json`` —— 安装版：用户目录
  4. ``--config`` 显式指定的文件
  5. 环境变量 ``LY_ENDPOINT`` / ``LY_API_KEY`` / ``LY_MODEL`` / ``LY_TIMEOUT``

* 配置值不合法时不抛异常炸掉程序，而是收集到 ``Config.warnings`` 里，由界面提示用户。
"""

from __future__ import annotations

import copy
import json
import os
import sys
from dataclasses import MISSING, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List, Optional

APP_NAME = "LY无感翻译"          # 目录/进程名，不要带空格
APP_TITLE = "LY 无感翻译"        # 界面/任务栏上显示的标题
APP_ID = "LYTranslator"

DEFAULT_ENDPOINT = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-chat"


# --------------------------------------------------------------------------- #
# 路径
# --------------------------------------------------------------------------- #
def app_dir() -> Path:
    """程序所在目录：打包后是 exe 目录，开发时是项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def user_config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_NAME


def user_config_path() -> Path:
    return user_config_dir() / "config.json"


def user_state_path() -> Path:
    """窗口位置等运行期状态，与用户配置分开存放，避免污染 config.json。"""
    return user_config_dir() / "state.json"


def user_history_path() -> Path:
    """翻译历史单独一个文件，方便用户自己查看或删除。"""
    return user_config_dir() / "history.json"


# --------------------------------------------------------------------------- #
# 配置结构
# --------------------------------------------------------------------------- #
@dataclass
class ApiConfig:
    """翻译接口配置。"""

    provider: str = "openai"          # openai | generic
    endpoint: str = DEFAULT_ENDPOINT
    api_key: str = ""
    model: str = DEFAULT_MODEL
    timeout: float = 15.0
    retries: int = 1
    temperature: float = 0.0
    max_chars: int = 5000
    headers: Dict[str, str] = field(default_factory=dict)   # 追加/覆盖请求头
    request: Dict[str, Any] = field(default_factory=dict)   # generic provider 的模板


@dataclass
class UiConfig:
    always_on_top: bool = True
    auto_translate: bool = True       # 停止输入后自动翻译
    debounce_ms: int = 450
    opacity: float = 1.0
    width: int = 470
    height: int = 366
    tray: bool = True
    show_hint: bool = True
    history_limit: int = 20           # 翻译历史保留条数


@dataclass
class HotkeyConfig:
    enabled: bool = True
    toggle_window: str = "Ctrl+Alt+T"     # 显示/隐藏窗口
    translate: str = "Ctrl+Alt+Enter"     # 立即翻译
    copy: str = "Ctrl+Alt+C"              # 复制译文


@dataclass
class Config:
    api: ApiConfig = field(default_factory=ApiConfig)
    ui: UiConfig = field(default_factory=UiConfig)
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)
    path: Optional[Path] = None                       # 实际生效的配置文件
    warnings: List[str] = field(default_factory=list)

    @property
    def configured(self) -> bool:
        return bool(self.api.endpoint.strip())


# --------------------------------------------------------------------------- #
# 默认配置样例（首次运行自动落盘，用户照着填即可）
# --------------------------------------------------------------------------- #
EXAMPLE_CONFIG: Dict[str, Any] = {
    "_comment": "接口地址与鉴权信息都在这里配置；改完重启程序生效。",
    "api": {
        "provider": "openai",
        "endpoint": DEFAULT_ENDPOINT,
        "api_key": "",
        "model": DEFAULT_MODEL,
        "timeout": 15,
        "retries": 1,
        "temperature": 0,
        "max_chars": 5000,
        "headers": {},
        "request": {
            "_comment": "provider=generic 时生效：{text} {source} {target} 会被替换",
            "method": "POST",
            "body": '{"q": "{text}", "from": "{source}", "to": "{target}"}',
            "response_path": "data.translated_text",
        },
    },
    "ui": {
        "always_on_top": True,
        "auto_translate": True,
        "debounce_ms": 450,
        "opacity": 1.0,
        "width": 470,
        "height": 366,
        "tray": True,
        "show_hint": True,
        "history_limit": 20,
    },
    "hotkeys": {
        "enabled": True,
        "toggle_window": "Ctrl+Alt+T",
        "translate": "Ctrl+Alt+Enter",
        "copy": "Ctrl+Alt+C",
    },
}


def _deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("配置文件根节点必须是 JSON 对象")
    return data


def ensure_user_config() -> Path:
    """用户目录没有配置时，写一份带注释的样例，方便直接改。"""
    target = user_config_path()
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(EXAMPLE_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return target


def _build(cls, data: Dict[str, Any], warnings: List[str]):
    """按 dataclass 字段做宽松转换：类型不对就回退默认值并记录告警。"""
    kwargs: Dict[str, Any] = {}
    for f in fields(cls):
        if f.name not in data:
            continue
        raw = data[f.name]
        default = None if f.default is MISSING else f.default
        # 注意：模块启用了 `from __future__ import annotations`，f.type 是字符串
        caster = {"bool": bool, "int": int, "float": float, "str": str}.get(str(f.type))
        try:
            if caster is None:
                kwargs[f.name] = raw
            elif caster is bool:
                kwargs[f.name] = raw if isinstance(raw, bool) else str(raw).strip().lower() in (
                    "1", "true", "yes", "on",
                )
            else:
                kwargs[f.name] = caster(raw)
        except (TypeError, ValueError):
            warnings.append(f"配置项 {f.name} 无效（{raw!r}），已使用默认值")
            if default is not None:
                kwargs[f.name] = default
    return cls(**kwargs)


def load_config(explicit_path: Optional[str] = None) -> Config:
    """加载并校验配置，永不抛异常。"""
    warnings: List[str] = []
    merged: Dict[str, Any] = {}

    candidates: List[Path] = []
    local = app_dir() / "config.json"
    if local.exists():
        candidates.append(local)
    try:
        user = ensure_user_config()
        if user.exists():
            candidates.append(user)
    except OSError as exc:  # 只读目录 / 权限问题
        warnings.append(f"无法写入用户配置目录：{exc}")
    if explicit_path:
        candidates.append(Path(explicit_path).expanduser())

    used: Optional[Path] = None
    for path in candidates:
        try:
            merged = _deep_merge(merged, _read_json(path))
            used = path
        except FileNotFoundError:
            warnings.append(f"配置文件不存在：{path}")
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            warnings.append(f"配置文件解析失败（{path.name}）：{exc}")

    api_data = merged.get("api", {}) if isinstance(merged.get("api"), dict) else {}

    # ---- 环境变量覆盖（CI / 临时换 key 不用改文件）----
    env_map = {
        "LY_ENDPOINT": ("endpoint", str),
        "LY_API_KEY": ("api_key", str),
        "LY_MODEL": ("model", str),
        "LY_TIMEOUT": ("timeout", float),
        "LY_PROVIDER": ("provider", str),
    }
    for env_name, (key, caster) in env_map.items():
        raw = os.environ.get(env_name)
        if raw is None or raw == "":
            continue
        try:
            api_data[key] = caster(raw)
        except (TypeError, ValueError):
            warnings.append(f"环境变量 {env_name} 无法解析，已忽略")

    cfg = Config(
        api=_build(ApiConfig, api_data, warnings),
        ui=_build(UiConfig, merged.get("ui", {}) or {}, warnings),
        hotkeys=_build(HotkeyConfig, merged.get("hotkeys", {}) or {}, warnings),
        path=used,
        warnings=warnings,
    )
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    api = cfg.api
    api.provider = (api.provider or "openai").strip().lower()
    if api.provider not in ("openai", "generic"):
        cfg.warnings.append(f"未知的 provider：{api.provider}，已回退为 openai")
        api.provider = "openai"

    api.endpoint = (api.endpoint or "").strip()
    if not api.endpoint:
        cfg.warnings.append("未配置接口地址（api.endpoint），翻译功能不可用")

    api.timeout = min(max(float(api.timeout or 15.0), 3.0), 120.0)
    api.retries = min(max(int(api.retries or 0), 0), 3)
    api.max_chars = min(max(int(api.max_chars or 5000), 200), 20000)

    if api.provider == "openai" and not (api.model or "").strip():
        cfg.warnings.append("未配置模型名（api.model）")

    if api.api_key and not str(api.api_key).strip():
        api.api_key = ""

    ui = cfg.ui
    ui.width = min(max(int(ui.width or 470), 360), 1200)
    ui.height = min(max(int(ui.height or 366), 280), 900)
    ui.debounce_ms = min(max(int(ui.debounce_ms or 450), 120), 3000)
    ui.opacity = min(max(float(ui.opacity or 1.0), 0.5), 1.0)
    ui.history_limit = min(max(int(ui.history_limit or 20), 5), 200)
    # api_key 为空不算错误：自建 / 免鉴权接口也合法，等接口返回 401 时再给准确提示


def to_example_json() -> str:
    return json.dumps(EXAMPLE_CONFIG, ensure_ascii=False, indent=2)
