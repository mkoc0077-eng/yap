"""Shared Gemini configuration and safe error classification for JARVIS."""
from __future__ import annotations

import os
import re
from typing import Any

from app_config import get_app_config_value

# Match the known-working JARVIS build. Do not inherit a stale environment
# override from the broken build.
LIVE_MODEL = "models/gemini-2.5-flash-native-audio-latest"
VISION_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-flash")
API_VERSION = "v1alpha"

_INVALID_KEY_VALUES = {"none", "null", "undefined", "your_api_key", "your-api-key", "changeme"}


def normalize_api_key(value: Any) -> str:
    """Return a usable Gemini key, accepting current AQ and legacy AIzaSy keys.

    Google may issue different key prefixes over time. The Gemini API, not the
    prefix, validates the credential, so JARVIS deliberately does not enforce
    an AIzaSy-only format. Quotes/backticks copied from a terminal are removed.
    """
    if not isinstance(value, str):
        return ""
    key = value.strip().strip('"\'`').strip()
    if not key or key.casefold() in _INVALID_KEY_VALUES:
        return ""
    return key


def get_gemini_api_key() -> str:
    """Prefer the key saved through JARVIS UI; use environment as fallback."""
    return normalize_api_key(get_app_config_value("gemini_api_key", "")) or normalize_api_key(
        os.environ.get("GEMINI_API_KEY")
    )


def gemini_http_options(api_key: str, api_version: str = API_VERSION,
                        timeout_ms: int | None = None) -> dict[str, Any]:
    """Build explicit Developer API options for current and legacy key formats."""
    options = {
        "api_version": api_version,
        "headers": {"x-goog-api-key": normalize_api_key(api_key)},
    }
    if timeout_ms is not None:
        options["timeout"] = max(1, int(timeout_ms))
        # Research must return one explicit outcome; the SDK default may make
        # five 120-second attempts and outlive the UI/agent wait window.
        options["retry_options"] = {"attempts": 1}
    return options


def classify_gemini_error(exc: BaseException | str | None) -> str:
    """Map SDK/WebSocket errors to a small, stable set of safe categories."""
    pieces: list[str] = []
    if exc is not None:
        pieces.append(str(exc))
        for attr in ("code", "status", "status_code", "reason", "message"):
            value = getattr(exc, attr, None)
            if value is not None:
                pieces.append(str(value))
    text = " ".join(pieces).casefold()
    compact = re.sub(r"\s+", " ", text)

    if any(marker in compact for marker in (
        "quota", "resource_exhausted", "resource exhausted", "billing",
        "exceeded your current limit", "daily limit exceeded",
    )):
        return "quota"
    if any(marker in compact for marker in (
        "invalid api key", "api key not valid", "unauthorized", "permission denied",
        "permission_denied", "unauthenticated", "authentication failed", "401", "403",
    )):
        return "auth"
    if any(marker in compact for marker in (
        "rate limit", "too many requests", "429", "retry-after",
    )):
        return "rate_limit"
    if any(marker in compact for marker in (
        "timeout", "timed out", "time out", "readtimeout", "connecttimeout",
    )):
        return "timeout"
    if any(marker in compact for marker in (
        "connection reset", "connection refused", "connection closed", "1011",
        "temporarily unavailable", "service unavailable",
        "server error", "502", "503", "504", "network is unreachable",
    )):
        return "transient"
    if any(marker in compact for marker in (
        "model not found", "not_found", "unknown model", "invalid argument",
        "unsupported model",
    )):
        return "model"
    return "unknown"


def needs_user_action(category: str) -> bool:
    """Don't hammer a quota-limited, rate-limited or unauthenticated API."""
    return category in {"quota", "rate_limit", "auth", "missing_key", "model"}


def friendly_gemini_error(exc: BaseException | str | None) -> str:
    """User-facing Turkish message; never echo raw SDK payloads or credentials."""
    category = classify_gemini_error(exc)
    if category == "quota":
        return (
            "Gemini API kullanım kotası dolmuş. Bu bir kod/API anahtarı değiştirme hatası değil; "
            "Google AI Studio'da kullandığın projenin model kotasını kontrol et. Kota düzelince "
            "API ayarlarında anahtarı yeniden kaydet veya JARVIS'i yeniden başlat."
        )
    if category == "rate_limit":
        return (
            "Gemini API hız sınırına ulaşıldı. JARVIS sürekli tekrar denemeyecek; "
            "biraz bekleyip API ayarlarında anahtarı yeniden kaydet."
        )
    if category == "timeout":
        return "Gemini isteği zaman aşımına uğradı. Sonuç alınamadı; bağlantıyı kontrol edip yeniden deneyin."
    if category == "auth":
        return "Gemini API anahtarı geçersiz veya yetkisiz. API ayarlarından doğru anahtarı kaydedip tekrar dene."
    if category == "transient":
        return "Gemini bağlantısı geçici olarak kesildi. İnterneti kontrol et; JARVIS artan aralıklarla yeniden deneyecek."
    if category == "missing_key":
        return "Gemini API anahtarı boş veya ayarlanmamış. API ayarlarından geçerli bir anahtar gir."
    if category == "model":
        return (
            f"Gemini Live modeli ({LIVE_MODEL}) bu projede kullanılamıyor. "
            "JARVIS_GEMINI_LIVE_MODEL ayarını kontrol et veya Google AI Studio'da Live API erişimini aç."
        )
    return "Gemini bağlantısı kurulamadı. API anahtarını ve internet bağlantısını kontrol et."
