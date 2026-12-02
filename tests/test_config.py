"""配置层单元测试。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config as C  # noqa: E402


class MergeTest(unittest.TestCase):
    def test_deep_merge(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        patch = {"a": {"y": 9}, "c": 4}
        merged = C._deep_merge(base, patch)
        self.assertEqual(merged["a"], {"x": 1, "y": 9})
        self.assertEqual(merged["b"], 3)
        self.assertEqual(merged["c"], 4)
        self.assertEqual(base["a"]["y"], 2)  # 不污染原对象


class LoadConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg_path = Path(self.tmp.name) / "config.json"
        patch = mock.patch.object(C, "ensure_user_config", return_value=self.cfg_path)
        patch.start()
        self.addCleanup(patch.stop)

    def _write(self, data: dict) -> None:
        self.cfg_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_defaults_when_missing(self):
        cfg = C.load_config()
        self.assertEqual(cfg.api.provider, "openai")
        self.assertTrue(cfg.ui.always_on_top)
        self.assertEqual(cfg.hotkeys.toggle_window, "Ctrl+Alt+T")
        self.assertEqual(cfg.warnings, [])
        self.assertTrue(cfg.configured)

    def test_empty_endpoint_warns(self):
        self._write({"api": {"endpoint": ""}})
        cfg = C.load_config()
        self.assertFalse(cfg.configured)
        self.assertTrue(any("接口地址" in w for w in cfg.warnings))

    def test_read_values(self):
        self._write({"api": {"endpoint": "https://a/b", "api_key": "k", "timeout": 8},
                     "ui": {"width": 500, "always_on_top": False}})
        cfg = C.load_config()
        self.assertEqual(cfg.api.endpoint, "https://a/b")
        self.assertEqual(cfg.api.timeout, 8)
        self.assertEqual(cfg.ui.width, 500)
        self.assertFalse(cfg.ui.always_on_top)

    def test_invalid_type_falls_back(self):
        self._write({"ui": {"width": "宽"}})
        cfg = C.load_config()
        self.assertEqual(cfg.ui.width, 470)
        self.assertTrue(any("width" in w for w in cfg.warnings))

    def test_clamp_timeout(self):
        self._write({"api": {"endpoint": "https://a/b", "timeout": 999}})
        self.assertEqual(C.load_config().api.timeout, 120.0)

    def test_unknown_provider_falls_back(self):
        self._write({"api": {"provider": "aliens"}})
        cfg = C.load_config()
        self.assertEqual(cfg.api.provider, "openai")
        self.assertTrue(any("provider" in w for w in cfg.warnings))

    def test_broken_json_does_not_crash(self):
        self.cfg_path.write_text("{ not json", encoding="utf-8")
        cfg = C.load_config()
        self.assertEqual(cfg.api.provider, "openai")
        self.assertTrue(any("解析失败" in w for w in cfg.warnings))

    def test_env_override(self):
        self._write({"api": {"endpoint": "https://a/b", "api_key": "file-key"}})
        with mock.patch.dict(os.environ, {"LY_API_KEY": "env-key", "LY_MODEL": "m2"}):
            cfg = C.load_config()
        self.assertEqual(cfg.api.api_key, "env-key")
        self.assertEqual(cfg.api.model, "m2")

    def test_boolean_strings(self):
        self._write({"ui": {"auto_translate": "false"}})
        self.assertFalse(C.load_config().ui.auto_translate)


class ExampleConfigTest(unittest.TestCase):
    def test_example_is_valid_json_and_loads(self):
        path = Path(__file__).resolve().parent.parent / "config.example.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn("api", data)
        self.assertIn("endpoint", data["api"])

    def test_example_matches_defaults(self):
        self.assertEqual(C.EXAMPLE_CONFIG["api"]["provider"], "openai")


if __name__ == "__main__":
    unittest.main()
