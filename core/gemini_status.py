"""User-facing Gemini status messages.

Diagnostics may keep the raw exception in a debug log, but the normal HUD should
not expose noisy provider strings or enter a red retry loop.
"""
from __future__ import annotations


def classify_gemini_status(error: object) -> str:
    text = str(error or "").lower()
    if any(marker in text for marker in ("429", "resource_exhausted", "quota", "rate limit")):
        return "quota"
    if any(marker in text for marker in ("api key not valid", "invalid api key", "unauthenticated", "401", "1007")):
        return "credentials"
    if any(marker in text for marker in ("timeout", "timed out", "getaddrinfo", "connection refused", "cannot connect")):
        return "network"
    if any(marker in text for marker in ("404", "not found", "not supported", "403", "permission")):
        return "model_access"
    return "unknown"


def user_facing_gemini_status(error: object) -> str:
    messages = {
        "quota": "Sesli Gemini bağlantısı şu an kullanım sınırında; JARVIS yazılı sohbeti açık tutuyor.",
        "credentials": "Sesli Gemini bağlantısı için API anahtarını Ayarlar bölümünden kontrol et; JARVIS kırmızı hata döngüsüne girmedi.",
        "network": "Gemini bağlantısı geçici olarak ulaşılamıyor; JARVIS yeniden deneyecek ve yazılı sohbeti açık tutacak.",
        "model_access": "Seçili Gemini Live modeli bu anahtarla kullanılamıyor; uygun model bulunana kadar sesli bağlantı beklemede.",
        "unknown": "Sesli Gemini bağlantısı beklemede; ayrıntı yalnız tanı günlüğüne yazıldı.",
    }
    return messages[classify_gemini_status(error)]
