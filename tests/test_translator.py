"""翻译层单元测试：不联网，全部靠打桩。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import translator as T  # noqa: E402
from app.config import ApiConfig  # noqa: E402


def _api(**kwargs) -> ApiConfig:
    base = dict(
        endpoint="https://example.com/v1/chat/completions",
        api_key="sk-test",
        model="test-model",
    )
    base.update(kwargs)
    return ApiConfig(**base)


class CleanTranslationTest(unittest.TestCase):
    def test_strip_quotes_and_prefix(self):
        self.assertEqual(T.clean_translation('"Hello there"'), "Hello there")
        self.assertEqual(T.clean_translation("译文：Hello there"), "Hello there")
        self.assertEqual(T.clean_translation("  多行\n文本  "), "多行\n文本")

    def test_keep_inner_quotes(self):
        text = 'He said "hi" to me'
        self.assertEqual(T.clean_translation(text), text)

    def test_chinese_quotes_pair(self):
        self.assertEqual(T.clean_translation("“你好世界”"), "你好世界")


class PickPathTest(unittest.TestCase):
    def test_dict_and_list(self):
        data = {"data": {"translations": [{"text": "hi"}]}}
        self.assertEqual(T.pick_path(data, "data.translations.0.text"), "hi")

    def test_missing_key(self):
        with self.assertRaises((KeyError, IndexError, TypeError)):
            T.pick_path({"a": 1}, "b.c")


class HttpErrorMappingTest(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(T._http_error(401, "").code, "auth")
        self.assertEqual(T._http_error(403, "").code, "auth")
        self.assertEqual(T._http_error(429, "").code, "rate")
        self.assertEqual(T._http_error(503, "").code, "server")
        self.assertEqual(T._http_error(404, "").code, "http")


class OpenAIProviderTest(unittest.TestCase):
    def test_payload_contains_direction(self):
        provider = T.OpenAICompatibleProvider(_api())
        payload = provider.build_payload("你好", "zh", "en")
        self.assertEqual(payload["model"], "test-model")
        self.assertIn("中文", payload["messages"][1]["content"])
        self.assertIn("英文", payload["messages"][1]["content"])
        self.assertIn("你好", payload["messages"][1]["content"])

    def test_headers(self):
        headers = T.OpenAICompatibleProvider(_api(headers={"X-Extra": "1"})).build_headers()
        self.assertEqual(headers["Authorization"], "Bearer sk-test")
        self.assertEqual(headers["X-Extra"], "1")

    def test_translate_ok(self):
        body = {"choices": [{"message": {"content": '  "Hello world"  '}}]}
        with mock.patch.object(T, "http_request", return_value=(200, json.dumps(body))):
            out = T.Translator(_api()).translate("你好", "zh", "en")
        self.assertEqual(out, "Hello world")

    def test_bad_structure(self):
        with mock.patch.object(T, "http_request", return_value=(200, '{"foo": 1}')):
            with self.assertRaises(T.TranslateError) as ctx:
                T.Translator(_api()).translate("你好", "zh", "en")
        self.assertEqual(ctx.exception.code, "response")

    def test_empty_content(self):
        body = {"choices": [{"message": {"content": "   "}}]}
        with mock.patch.object(T, "http_request", return_value=(200, json.dumps(body))):
            with self.assertRaises(T.TranslateError) as ctx:
                T.Translator(_api()).translate("你好", "zh", "en")
        self.assertEqual(ctx.exception.code, "empty")


class GenericProviderTest(unittest.TestCase):
    def test_template_and_path(self):
        api = _api(
            provider="generic",
            request={
                "method": "POST",
                "body": '{"q": "{text}", "from": "{source}", "to": "{target}"}',
                "response_path": "data.0.text",
            },
        )
        provider = T.GenericHttpProvider(api)
        body = provider.build_body('他说"你好"', "zh", "en")
        parsed = json.loads(body)          # 文本里的引号必须被转义，JSON 仍然合法
        self.assertEqual(parsed["q"], '他说"你好"')
        self.assertEqual(parsed["from"], "zh")

        with mock.patch.object(T, "http_request", return_value=(200, '{"data":[{"text":"Hello"}]}')):
            out = T.Translator(api).translate('他说"你好"', "zh", "en")
        self.assertEqual(out, "Hello")

    def test_bad_path(self):
        api = _api(provider="generic", request={"response_path": "nope"})
        with mock.patch.object(T, "http_request", return_value=(200, '{"data": 1}')):
            with self.assertRaises(T.TranslateError) as ctx:
                T.Translator(api).translate("你好", "zh", "en")
        self.assertEqual(ctx.exception.code, "response")

    def test_get_with_url_template(self):
        """GET 型接口：占位符写进 URL，且不带请求体。"""
        api = _api(
            provider="generic",
            endpoint="https://api.example.com/get?q={text}&lp={source}|{target}",
            request={"method": "GET", "body": "", "response_path": "responseData.text"},
        )
        captured = {}

        def fake_http(method, url, headers, body, timeout):
            captured.update(method=method, url=url, body=body)
            return 200, '{"responseData": {"text": "Hello"}}'

        with mock.patch.object(T, "http_request", side_effect=fake_http):
            out = T.Translator(api).translate("你好 世界", "zh", "en")

        self.assertEqual(out, "Hello")
        self.assertEqual(captured["method"], "GET")
        self.assertIsNone(captured["body"])
        self.assertIn("q=%E4%BD%A0%E5%A5%BD%20%E4%B8%96%E7%95%8C", captured["url"])
        self.assertIn("lp=zh|en", captured["url"])


class TranslatorGuardTest(unittest.TestCase):
    def test_missing_endpoint(self):
        with self.assertRaises(T.TranslateError) as ctx:
            T.Translator(_api(endpoint="")).translate("你好", "zh", "en")
        self.assertEqual(ctx.exception.code, "config")

    def test_too_long(self):
        with self.assertRaises(T.TranslateError) as ctx:
            T.Translator(_api(max_chars=10)).translate("很长" * 20, "zh", "en")
        self.assertEqual(ctx.exception.code, "too_long")

    def test_empty_input_returns_empty(self):
        self.assertEqual(T.Translator(_api()).translate("   ", "zh", "en"), "")

    def test_same_language_passthrough(self):
        self.assertEqual(T.Translator(_api()).translate("abc", "en", "en"), "abc")

    def test_retry_then_success(self):
        calls = {"n": 0}

        class Flaky(T.BaseProvider):
            def translate(self, text, source, target):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise T.TranslateError("timeout", "超时")
                return "ok"

        translator = T.Translator(_api(retries=1))
        translator.provider = Flaky(_api())
        self.assertEqual(translator.translate("你好", "zh", "en"), "ok")
        self.assertEqual(calls["n"], 2)

    def test_no_retry_on_auth_error(self):
        calls = {"n": 0}

        class Denied(T.BaseProvider):
            def translate(self, text, source, target):
                calls["n"] += 1
                raise T.TranslateError("auth", "鉴权失败")

        translator = T.Translator(_api(retries=2))
        translator.provider = Denied(_api())
        with self.assertRaises(T.TranslateError):
            translator.translate("你好", "zh", "en")
        self.assertEqual(calls["n"], 1)


class DetectLangTest(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(T.detect_lang("你好"), "zh")
        self.assertEqual(T.detect_lang("hello"), "en")
        self.assertEqual(T.detect_lang(""), "zh")


if __name__ == "__main__":
    unittest.main()
