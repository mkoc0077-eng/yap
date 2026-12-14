"""Local text runtime for JARVIS.

This module deliberately uses only the Python standard library.  It provides a
real, optional Ollama fallback for typed commands when Gemini Live is not
configured or temporarily unavailable.  It never fabricates an answer: an
unavailable local server is reported as an explicit diagnostic.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2:3b"


@dataclass(frozen=True)
class LocalRuntimeResult:
    ok: bool
    text: str = ""
    error: str = ""
    model: str = ""


class LocalRuntime:
    """Small Ollama HTTP client with bounded timeouts and clear errors."""

    def __init__(self, base_url: str | None = None, model: str | None = None,
                 timeout: float | None = None):
        self.base_url = (base_url or os.getenv("JARVIS_OLLAMA_BASE_URL")
                         or DEFAULT_BASE_URL).rstrip("/")
        self.model = (model or os.getenv("JARVIS_OLLAMA_MODEL")
                      or DEFAULT_MODEL).strip()
        try:
            self.timeout = max(1.0, min(float(timeout or os.getenv("JARVIS_OLLAMA_TIMEOUT", "45")), 180.0))
        except (TypeError, ValueError):
            self.timeout = 45.0

    def _request(self, path: str, payload: dict | None = None) -> dict:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST" if payload is not None else "GET",
        )
        with urlopen(request, timeout=self.timeout) as response:
            raw = response.read().decode("utf-8")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("Ollama geçersiz JSON yanıtı döndürdü")
        return value

    def health(self) -> LocalRuntimeResult:
        try:
            self._request("/api/tags")
            return LocalRuntimeResult(True, model=self.model)
        except HTTPError as exc:
            return LocalRuntimeResult(False, error=f"Ollama HTTP {exc.code}", model=self.model)
        except (URLError, TimeoutError, OSError) as exc:
            return LocalRuntimeResult(False, error=f"Ollama erişilemiyor: {exc.reason if hasattr(exc, 'reason') else exc}", model=self.model)
        except Exception as exc:
            return LocalRuntimeResult(False, error=f"Ollama tanılama hatası: {exc}", model=self.model)

    def chat(self, message: str, system_prompt: str = "") -> LocalRuntimeResult:
        message = str(message or "").strip()
        if not message:
            return LocalRuntimeResult(False, error="Boş komut gönderilemez", model=self.model)
        messages = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt.strip()})
        messages.append({"role": "user", "content": message})
        try:
            data = self._request("/api/chat", {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": 0.2},
            })
            response = data.get("message", {}).get("content", "")
            if not isinstance(response, str) or not response.strip():
                return LocalRuntimeResult(False, error="Ollama boş yanıt döndürdü", model=self.model)
            return LocalRuntimeResult(True, text=response.strip(), model=self.model)
        except HTTPError as exc:
            if exc.code == 404:
                return LocalRuntimeResult(False, error=f"Ollama modeli bulunamadı: {self.model}", model=self.model)
            return LocalRuntimeResult(False, error=f"Ollama HTTP {exc.code}", model=self.model)
        except (URLError, TimeoutError, OSError) as exc:
            return LocalRuntimeResult(False, error=f"Ollama erişilemiyor: {exc.reason if hasattr(exc, 'reason') else exc}", model=self.model)
        except Exception as exc:
            return LocalRuntimeResult(False, error=f"Ollama yanıt hatası: {exc}", model=self.model)
