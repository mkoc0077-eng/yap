from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from gemini_runtime import (
    API_VERSION,
    LIVE_MODEL,
    classify_gemini_error,
    friendly_gemini_error,
    gemini_http_options,
    get_gemini_api_key,
    needs_user_action,
    normalize_api_key,
)


class GeminiRuntimeTests(unittest.TestCase):
    def test_current_live_model_and_sdk_api_version(self):
        self.assertEqual(LIVE_MODEL, "models/gemini-2.5-flash-native-audio-latest")
        self.assertEqual(API_VERSION, "v1alpha")

    def test_quota_error_from_websocket_1011_is_persistent(self):
        error = RuntimeError("(1011 None, You exceeded your current quota, please check your plan and billing details.)")
        self.assertEqual(classify_gemini_error(error), "quota")
        self.assertTrue(needs_user_action("quota"))
        message = friendly_gemini_error(error)
        self.assertIn("kota", message.casefold())
        self.assertNotIn("1011", message)

    def test_rate_limit_and_auth_require_user_action(self):
        self.assertEqual(classify_gemini_error("429 Too many requests; retry after a short delay"), "rate_limit")
        self.assertTrue(needs_user_action("rate_limit"))
        self.assertEqual(classify_gemini_error("429 RESOURCE_EXHAUSTED"), "quota")
        self.assertEqual(classify_gemini_error("API key not valid; 403"), "auth")
        self.assertTrue(needs_user_action("auth"))

    def test_transient_connection_error_can_back_off(self):
        self.assertEqual(classify_gemini_error("WebSocket connection reset; 503"), "transient")
        self.assertFalse(needs_user_action("transient"))

    def test_timeout_is_reported_separately_from_general_transient_errors(self):
        self.assertEqual(classify_gemini_error("ReadTimeout after 120 seconds"), "timeout")
        self.assertIn("zaman aşımına", friendly_gemini_error("ReadTimeout"))

    def test_permission_and_model_errors_are_actionable(self):
        self.assertEqual(classify_gemini_error("PERMISSION_DENIED: unregistered caller"), "auth")
        self.assertEqual(classify_gemini_error("Model not found: gemini-invalid-live"), "model")
        self.assertTrue(needs_user_action("model"))

    def test_empty_and_placeholder_keys_are_rejected(self):
        for value in (None, "", "  ", "None", "null", "YOUR_API_KEY"):
            self.assertEqual(normalize_api_key(value), "")

    def test_current_aq_and_legacy_aiza_keys_are_not_rejected_by_prefix(self):
        self.assertEqual(normalize_api_key(" AQ.example-key `"), "AQ.example-key")
        self.assertEqual(normalize_api_key('"AIzaSy.example-key"'), "AIzaSy.example-key")

    def test_developer_api_header_is_explicit(self):
        options = gemini_http_options(" AQ.example-key `")
        self.assertEqual(options["headers"]["x-goog-api-key"], "AQ.example-key")

    def test_http_timeout_is_optional_and_measured_in_milliseconds(self):
        self.assertNotIn("timeout", gemini_http_options("test-key"))
        options = gemini_http_options("test-key", timeout_ms=120_000)
        self.assertEqual(options["timeout"], 120_000)
        self.assertEqual(options["retry_options"]["attempts"], 1)

    def test_saved_ui_key_precedes_env_key_without_exposing_it(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "  env-secret-value  "}, clear=False), \
             patch("gemini_runtime.get_app_config_value", return_value="local-secret-value"):
            self.assertEqual(get_gemini_api_key(), "local-secret-value")

    def test_environment_key_is_fallback_for_empty_local_setting(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "env-secret-value"}, clear=False), \
             patch("gemini_runtime.get_app_config_value", return_value=""):
            self.assertEqual(get_gemini_api_key(), "env-secret-value")

    def test_placeholder_environment_key_is_rejected(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "None"}, clear=False), \
             patch("gemini_runtime.get_app_config_value", return_value=""):
            self.assertEqual(get_gemini_api_key(), "")


if __name__ == "__main__":
    unittest.main()
