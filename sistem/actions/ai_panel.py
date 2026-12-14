"""Multi-model business reasoning panel for JARVIS.

Gemini remains the runtime voice brain. Claude and OpenAI are optional text
analysis providers. Manus is represented as the local orchestration layer; it
is not exposed as a model or given hidden credentials.
"""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from gemini_runtime import API_VERSION, gemini_http_options, get_gemini_api_key


def provider_status() -> dict[str, Any]:
    return {
        "gemini": {"role": "primary voice/runtime brain", "configured": bool(get_gemini_api_key())},
        "claude": {
            "role": "optional second-opinion analyst",
            "configured": bool(str(os.environ.get("ANTHROPIC_API_KEY", "") or "").strip()),
            "model": os.environ.get("JARVIS_CLAUDE_MODEL", "claude-sonnet-4-5-20250929"),
        },
        "openai": {
            "role": "optional fallback analyst",
            "configured": bool(str(os.environ.get("OPENAI_API_KEY", "") or "").strip()),
            "model": os.environ.get("JARVIS_OPENAI_MODEL", "gpt-4o-mini"),
        },
        "manus": {"role": "orchestration, tools, files and tests", "configured": True},
        "provider_order": _provider_order(),
        "note": "Gemini sesli çekirdektir; Claude/OpenAI metin analizinde yedek sağlayıcılardır.",
    }


def _provider_order() -> list[str]:
    raw = os.environ.get("JARVIS_AI_PROVIDER_ORDER", "gemini,claude,openai")
    allowed = {"gemini", "claude", "openai"}
    order = [item.strip().lower() for item in raw.split(",") if item.strip().lower() in allowed]
    return order or ["gemini", "claude", "openai"]


def _claude_second_opinion(prompt: str) -> str:
    api_key = str(os.environ.get("ANTHROPIC_API_KEY", "") or "").strip()
    if not api_key:
        return "Claude ikinci görüşü kullanılamıyor: ANTHROPIC_API_KEY ayarlanmamış."
    model = os.environ.get("JARVIS_CLAUDE_MODEL", "claude-sonnet-4-5-20250929")
    body = json.dumps({
        "model": model,
        "max_tokens": 1200,
        "system": "Türkçe konuş. E-ticaret ve online gelir kararlarında varsayımları, riskleri ve test adımlarını belirt.",
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    req = Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
        "accept": "application/json",
    })
    try:
        with urlopen(req, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Claude API HTTP {exc.code}; anahtar/model erişimini kontrol et.") from None
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise RuntimeError("Claude API bağlantısı başarısız.") from None
    parts = payload.get("content") or []
    text = "\n".join(str(part.get("text", "")) for part in parts if isinstance(part, dict)).strip()
    return text or "Claude boş yanıt verdi."


def _gemini_analysis(prompt: str) -> str:
    api_key = get_gemini_api_key()
    if not api_key:
        return "Gemini analizi kullanılamıyor: Gemini API anahtarı ayarlanmamış."
    try:
        from google import genai
    except ImportError:
        return "Gemini analizi kullanılamıyor: google-genai paketi kurulu değil."
    client = genai.Client(api_key=api_key, http_options=gemini_http_options(api_key, API_VERSION))
    response = client.models.generate_content(
        model=os.environ.get("JARVIS_GEMINI_TEXT_MODEL", "gemini-3-flash-preview"),
        contents=prompt,
    )
    return str(getattr(response, "text", "") or "Gemini boş yanıt verdi.").strip()


def _openai_analysis(prompt: str) -> str:
    api_key = str(os.environ.get("OPENAI_API_KEY", "") or "").strip()
    if not api_key:
        return "OpenAI analizi kullanılamıyor: OPENAI_API_KEY ayarlanmamış."
    base = os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("JARVIS_OPENAI_MODEL", "gpt-4o-mini")
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "Türkçe konuş. E-ticaret kararlarında varsayımları, riskleri ve test adımlarını belirt."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 1200,
    }).encode("utf-8")
    req = Request(f"{base}/chat/completions", data=body, method="POST", headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urlopen(req, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"OpenAI API HTTP {exc.code}; anahtar/model erişimini kontrol et.") from None
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise RuntimeError("OpenAI API bağlantısı başarısız.") from None
    choices = payload.get("choices") or []
    message = choices[0].get("message", {}) if choices and isinstance(choices[0], dict) else {}
    return str(message.get("content", "") or "OpenAI boş yanıt verdi.").strip()


def _auto_analysis(prompt: str) -> tuple[str, str]:
    """Try configured providers in user-defined order without exposing keys."""
    handlers = {"gemini": _gemini_analysis, "claude": _claude_second_opinion, "openai": _openai_analysis}
    failures: list[str] = []
    for provider in _provider_order():
        try:
            text = handlers[provider](prompt)
            if text and "ayarlanmamış" not in text and "ayarlanmamis" not in text:
                return provider, text
            failures.append(provider)
        except Exception as exc:
            failures.append(f"{provider}: {type(exc).__name__}")
    return "none", "Kullanılabilir AI sağlayıcısı yok. Öncelik sırasını ve API anahtarlarını kontrol et."


def run_ai_panel(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "status") or "status").lower()
    if action == "status":
        return provider_status()
    if action in {"gemini", "analyze"}:
        return {"provider": "gemini", "text": _gemini_analysis(str(args.get("prompt", "")))}
    if action in {"claude", "second_opinion"}:
        return {"provider": "claude", "text": _claude_second_opinion(str(args.get("prompt", "")))}
    if action == "openai":
        return {"provider": "openai", "text": _openai_analysis(str(args.get("prompt", "")))}
    if action in {"auto", "best", "fallback"}:
        provider, text = _auto_analysis(str(args.get("prompt", "")))
        return {"provider": provider, "text": text}
    return {"error": "ai_panel action status | auto | gemini | claude | openai | second_opinion olmalı."}
