"""翻译逻辑层。

职责边界
--------
* 只负责「把一段中文/英文换成另一种语言」，不关心界面；
* 所有网络异常都翻译成 :class:`TranslateError`（带 code / message / hint），
  界面层只需要把 message 显示出来、把 hint 放进 tooltip；
* 接口协议做成 Provider，新增协议（百度、DeepL、自建网关…）只要实现
  :class:`BaseProvider` 并注册到 :data:`PROVIDERS` 即可，不用动界面代码。
"""

from __future__ import annotations

import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

from .config import ApiConfig

LANG_NAMES = {"zh": "中文", "en": "英文"}
LANG_TAGS = {"zh": "ZH", "en": "EN"}

SYSTEM_PROMPT = (
    "你是一个专业的中英互译引擎。请严格遵守以下规则：\n"
    "1. 只输出译文本身，不要解释、不要备注、不要用引号包裹、不要重复原文；\n"
    "2. 保持原文的语气、标点与换行结构；\n"
    "3. 数字、专有名词、代码、URL、邮箱原样保留；\n"
    "4. 如果原文已经是目标语言，输出其等价的规范表达，不要拒绝回答。"
)

# 可以重试的错误（网络抖动 / 服务端临时故障）
RETRYABLE = {"timeout", "network", "server"}

_QUOTE_PAIRS = {'"': '"', "'": "'", "“": "”", "‘": "’", "「": "」", "『": "』", "《": "》"}
_STRIP_PREFIXES = ("译文：", "译文:", "翻译：", "翻译:", "Translation:", "translation:")


class TranslateError(Exception):
    """统一的翻译错误，界面层只依赖这三个字段。"""

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def __str__(self) -> str:  # pragma: no cover - 便于日志
        return f"[{self.code}] {self.message}"


# --------------------------------------------------------------------------- #
# HTTP 封装
# --------------------------------------------------------------------------- #
def http_request(
    method: str,
    url: str,
    headers: Dict[str, str],
    body: Optional[bytes],
    timeout: float,
) -> Tuple[int, str]:
    """发一次 HTTP 请求，返回 (status, text)。失败统一抛 TranslateError。"""
    req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return int(resp.status), raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        detail = _read_error_body(exc)
        raise _http_error(exc.code, detail) from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise TranslateError(
                "timeout",
                f"请求超时（{timeout:g} 秒）",
                "网络较慢或接口无响应，可调大 api.timeout 后重试",
            ) from exc
        if isinstance(reason, socket.gaierror):
            raise TranslateError(
                "network", "域名解析失败", "接口地址可能写错了，或当前网络无法访问该域名"
            ) from exc
        if isinstance(reason, ssl.SSLError):
            raise TranslateError(
                "network", "HTTPS 证书校验失败", "检查系统时间/代理，或确认接口地址是否可信"
            ) from exc
        raise TranslateError(
            "network", f"网络连接失败：{reason}", "检查网络、代理或防火墙设置"
        ) from exc
    except (socket.timeout, TimeoutError) as exc:
        raise TranslateError(
            "timeout", f"请求超时（{timeout:g} 秒）", "网络较慢或接口无响应，可调大 api.timeout"
        ) from exc
    except ssl.SSLError as exc:
        raise TranslateError("network", "HTTPS 证书校验失败", "检查系统时间/代理设置") from exc
    except OSError as exc:
        raise TranslateError("network", f"网络异常：{exc}", "检查网络或代理设置") from exc


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read()
        return raw.decode("utf-8", errors="replace")[:300]
    except Exception:  # noqa: BLE001 - 读错误体失败不影响主流程
        return ""


def _http_error(status: int, detail: str) -> TranslateError:
    if status in (401, 403):
        return TranslateError(
            "auth",
            f"鉴权失败（HTTP {status}）",
            "api.api_key 不正确或已失效，请核对后重启程序",
        )
    if status == 404:
        return TranslateError(
            "http", "接口地址不存在（HTTP 404）", "检查 api.endpoint 是否完整（是否漏了 /v1 之类）"
        )
    if status == 429:
        return TranslateError(
            "rate", "请求过于频繁（HTTP 429）", "稍等几秒再试，或检查账户额度"
        )
    if 400 <= status < 500:
        return TranslateError(
            "http", f"请求被拒绝（HTTP {status}）", detail or "检查模型名、参数或账户状态"
        )
    if 500 <= status < 600:
        return TranslateError(
            "server", f"服务端错误（HTTP {status}）", "接口临时不可用，稍后重试"
        )
    return TranslateError("http", f"接口返回异常（HTTP {status}）", detail)


# --------------------------------------------------------------------------- #
# 文本后处理
# --------------------------------------------------------------------------- #
def clean_translation(text: str) -> str:
    """去掉模型偶尔附带的引号、前缀、多余空行。"""
    out = (text or "").strip()
    for prefix in _STRIP_PREFIXES:
        if out.startswith(prefix):
            out = out[len(prefix):].strip()
            break
    changed = True
    while changed and len(out) >= 2:
        changed = False
        for left, right in _QUOTE_PAIRS.items():
            if not (out.startswith(left) and out.endswith(right)):
                continue
            if left == right:
                paired = out.count(left) == 2          # 同一字符成对，如 "abc"
            else:
                paired = out.count(left) == 1 and out.count(right) == 1
            if paired:
                out = out[len(left):-len(right)].strip()
                changed = True
                break
    return out


def pick_path(data: Any, path: str) -> Any:
    """按 ``a.b.0.c`` 这种路径取值，兼容列表下标。"""
    cur = data
    if not path:
        return cur
    for seg in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(seg)]
        elif isinstance(cur, dict):
            cur = cur[seg]
        else:
            raise KeyError(path)
    return cur


def _loads(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise TranslateError(
            "response",
            "接口返回的不是合法 JSON",
            "确认 api.endpoint 指向的是翻译接口（不是网页地址）",
        ) from exc


# --------------------------------------------------------------------------- #
# Provider
# --------------------------------------------------------------------------- #
class BaseProvider:
    """翻译协议基类。"""

    name = "base"

    def __init__(self, api: ApiConfig) -> None:
        self.api = api

    def translate(self, text: str, source: str, target: str) -> str:  # pragma: no cover
        raise NotImplementedError


class OpenAICompatibleProvider(BaseProvider):
    """任何 OpenAI Chat Completions 兼容接口（DeepSeek / 通义 / Kimi / 自建网关…）。"""

    name = "openai"

    def build_payload(self, text: str, source: str, target: str) -> Dict[str, Any]:
        src_name = LANG_NAMES.get(source, source)
        tgt_name = LANG_NAMES.get(target, target)
        return {
            "model": self.api.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"把下面的{src_name}翻译成{tgt_name}：\n\n{text}"},
            ],
            "temperature": self.api.temperature,
            "stream": False,
        }

    def build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        key = (self.api.api_key or "").strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        headers.update({str(k): str(v) for k, v in (self.api.headers or {}).items()})
        return headers

    def translate(self, text: str, source: str, target: str) -> str:
        body = json.dumps(self.build_payload(text, source, target), ensure_ascii=False)
        _, raw = http_request(
            "POST",
            self.api.endpoint,
            self.build_headers(),
            body.encode("utf-8"),
            self.api.timeout,
        )
        data = _loads(raw)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            snippet = raw.strip().replace("\n", " ")[:120]
            raise TranslateError(
                "response",
                "返回结构不符合预期（未找到 choices[0].message.content）",
                f"接口返回片段：{snippet}",
            ) from exc
        return _ensure_text(content, raw)


class GenericHttpProvider(BaseProvider):
    """通用模板协议：自定义方法/请求体/响应路径，适配非 Chat 类的翻译 API。"""

    name = "generic"
    DEFAULT_TEMPLATE: Dict[str, Any] = {
        "method": "POST",
        "body": '{"text": "{text}", "source": "{source}", "target": "{target}"}',
        "response_path": "",
    }

    def _template(self) -> Dict[str, Any]:
        merged = dict(self.DEFAULT_TEMPLATE)
        merged.update({k: v for k, v in (self.api.request or {}).items() if not k.startswith("_")})
        return merged

    def build_body(self, text: str, source: str, target: str) -> str:
        tpl = self._template()
        body_tpl = str(tpl.get("body") or "")
        return _fill_template(body_tpl, text, source, target)

    def build_url(self, source: str, target: str, text: str) -> str:
        """endpoint 里也可以写 {text} {source} {target}，适配 GET 型接口。"""
        return _fill_template(self.api.endpoint, text, source, target, quote_text=True)

    def build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        key = (self.api.api_key or "").strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        headers.update({str(k): str(v) for k, v in (self.api.headers or {}).items()})
        return headers

    def translate(self, text: str, source: str, target: str) -> str:
        tpl = self._template()
        method = str(tpl.get("method") or "POST").upper()
        url = self.build_url(source, target, text)
        payload = None if method in ("GET", "HEAD") else self.build_body(text, source, target).encode("utf-8")
        _, raw = http_request(
            method,
            url,
            self.build_headers(),
            payload,
            self.api.timeout,
        )
        data = _loads(raw)
        path = str(tpl.get("response_path") or "")
        try:
            value = pick_path(data, path) if path else data
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            snippet = raw.strip().replace("\n", " ")[:120]
            raise TranslateError(
                "response",
                f"按 response_path={path!r} 没取到译文",
                f"接口返回片段：{snippet}",
            ) from exc
        if isinstance(value, (dict, list)):
            raise TranslateError("response", "response_path 指向的不是文本")
        return _ensure_text(value, raw)


def _json_escape(text: str) -> str:
    """模板替换时保持 JSON 合法。"""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def _fill_template(template: str, text: str, source: str, target: str,
                   quote_text: bool = False) -> str:
    """替换模板里的 {text} / {source} / {target} 等占位符。

    ``quote_text=True`` 用于 URL（需要百分号编码），否则按 JSON 字符串转义。
    """
    mapping = {
        "text": urllib.parse.quote(text, safe="") if quote_text else _json_escape(text),
        "source": source,
        "target": target,
        "source_name": LANG_NAMES.get(source, source),
        "target_name": LANG_NAMES.get(target, target),
    }
    out = template or ""
    for key, value in mapping.items():
        out = out.replace("{" + key + "}", value)
    return out


def _ensure_text(value: Any, raw: str) -> str:
    result = clean_translation(str(value if value is not None else ""))
    if not result:
        snippet = raw.strip().replace("\n", " ")[:120]
        raise TranslateError("empty", "接口返回了空译文", f"接口返回片段：{snippet}")
    return result


PROVIDERS = {
    OpenAICompatibleProvider.name: OpenAICompatibleProvider,
    GenericHttpProvider.name: GenericHttpProvider,
}


def create_provider(api: ApiConfig) -> BaseProvider:
    cls = PROVIDERS.get((api.provider or "openai").lower(), OpenAICompatibleProvider)
    return cls(api)


# --------------------------------------------------------------------------- #
# 对外门面
# --------------------------------------------------------------------------- #
class Translator:
    """翻译门面：参数校验 + 重试 + 错误归一。"""

    def __init__(self, api: ApiConfig) -> None:
        self.api = api
        self.provider = create_provider(api)

    def translate(self, text: str, source: str = "zh", target: str = "en") -> str:
        text = (text or "").strip()
        if not text:
            return ""
        if source == target:
            return text
        if not (self.api.endpoint or "").strip():
            raise TranslateError(
                "config",
                "还没配置翻译接口",
                "在 config.json 中填写 api.endpoint 与 api.api_key（首次运行已生成模板）",
            )
        if len(text) > self.api.max_chars:
            raise TranslateError(
                "too_long", f"文本太长（{len(text)} 字，上限 {self.api.max_chars} 字）", "拆成几段翻译"
            )

        attempts = max(0, int(self.api.retries)) + 1
        last: Optional[TranslateError] = None
        for index in range(attempts):
            try:
                return self.provider.translate(text, source, target)
            except TranslateError as exc:
                last = exc
                if exc.code not in RETRYABLE or index == attempts - 1:
                    raise
                time.sleep(0.35 * (index + 1))  # 轻微退避后重试
            except Exception as exc:  # noqa: BLE001 - 兜底，不让界面线程崩
                raise TranslateError(
                    "unknown", f"翻译失败：{exc}", "可尝试重启程序或检查配置"
                ) from exc
        raise last or TranslateError("unknown", "翻译失败")


def detect_lang(text: str) -> str:
    """粗略判断语种，仅用于「智能方向」提示，不参与强制逻辑。"""
    sample = (text or "")[:200]
    if not sample.strip():
        return "zh"
    han = sum(1 for ch in sample if "\u4e00" <= ch <= "\u9fff")
    return "zh" if han > 0 else "en"
