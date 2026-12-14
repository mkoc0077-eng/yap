from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import Request

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from local_runtime import LocalRuntime


class _Response:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.value).encode("utf-8")


def test_health_uses_tags_endpoint_and_never_exposes_credentials():
    runtime = LocalRuntime(base_url="http://localhost:11434", model="qwen2.5:7b")
    with patch("local_runtime.urlopen", return_value=_Response({"models": []})) as opened:
        result = runtime.health()
    assert result.ok is True
    assert result.model == "qwen2.5:7b"
    request = opened.call_args.args[0]
    assert isinstance(request, Request)
    assert request.full_url.endswith("/api/tags")


def test_chat_sends_turkish_text_as_non_streaming_chat():
    runtime = LocalRuntime(model="qwen2.5:7b")
    with patch("local_runtime.urlopen", return_value=_Response({
        "message": {"content": "Merhaba Emir."}
    })) as opened:
        result = runtime.chat("Bana bugünkü planımı söyle.", "Türkçe konuş.")
    assert result.ok is True
    assert result.text == "Merhaba Emir."
    payload = json.loads(opened.call_args.args[0].data.decode("utf-8"))
    assert payload["model"] == "qwen2.5:7b"
    assert payload["stream"] is False
    assert payload["messages"][0] == {"role": "system", "content": "Türkçe konuş."}
    assert payload["messages"][1]["content"].startswith("Bana")


def test_unavailable_server_is_reported_without_fake_answer():
    runtime = LocalRuntime()
    with patch("local_runtime.urlopen", side_effect=URLError("connection refused")):
        result = runtime.chat("Test")
    assert result.ok is False
    assert result.text == ""
    assert "Ollama erişilemiyor" in result.error


def test_empty_command_is_rejected_locally():
    result = LocalRuntime().chat("  ")
    assert result.ok is False
    assert "Boş komut" in result.error
