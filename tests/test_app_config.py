from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

import app_config


class AppConfigTests(unittest.TestCase):
    def test_corrupt_config_is_handled_with_safe_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "api_keys.json"
            path.write_text("{broken", encoding="utf-8")
            with patch.object(app_config, "CONFIG_PATH", path), patch.object(app_config, "CONFIG_DIR", path.parent):
                loaded = app_config.load_app_config()
                self.assertEqual(loaded["gemini_api_key"], "")
                self.assertEqual(loaded["voice"], "Charon")

    def test_config_save_is_atomic_and_round_trips_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "api_keys.json"
            with patch.object(app_config, "CONFIG_PATH", path), patch.object(app_config, "CONFIG_DIR", path.parent):
                saved = app_config.save_app_config({"gemini_api_key": "test-key-not-real"})
                self.assertTrue(path.is_file())
                self.assertFalse(path.with_name(path.name + ".tmp").exists())
                self.assertEqual(saved["gemini_api_key"], "test-key-not-real")
                self.assertEqual(app_config.load_app_config()["gemini_api_key"], "test-key-not-real")

    def test_placeholder_key_does_not_count_as_configured(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "api_keys.json"
            path.write_text('{"gemini_api_key":"None"}', encoding="utf-8")
            with patch.object(app_config, "CONFIG_PATH", path), patch.dict("os.environ", {}, clear=True):
                self.assertFalse(app_config.has_gemini_api_key())


if __name__ == "__main__":
    unittest.main()
