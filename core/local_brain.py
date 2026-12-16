"""Small deterministic, API-free brain for JARVIS essentials.

This is deliberately not presented as a general LLM. It handles predictable
local intents without network access and returns a truthful hand-off message
for requests that require Gemini, Gmail OAuth, or another external service.
"""

from __future__ import annotations

import re
import shutil
import socket
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class LocalReply:
    text: str
    handled: bool = True


def _clean(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def _status() -> str:
    try:
        host = socket.gethostname()
        internet = "bağlantı kontrol edilmedi"
        if shutil.which("ollama"):
            local_model = "Ollama bulundu"
        else:
            local_model = "yerel model sunucusu bulunamadı"
        return (
            f"API'siz yerel mod aktif. Bilgisayar: {host}. "
            f"Saat: {datetime.now().strftime('%d.%m.%Y %H:%M')}. "
            f"{local_model}; {internet}."
        )
    except Exception:
        return "API'siz yerel mod aktif; sistem durumu sınırlı okunabildi."


def respond(text: str) -> LocalReply:
    """Answer a safe, deterministic subset of Turkish commands locally."""
    raw = str(text or "").strip()
    q = _clean(raw)
    if not q:
        return LocalReply("API'siz yerel beyin hazır. Bir komut yazabilirsin.")

    if any(x in q for x in ("durum", "sistem durumu", "status", "nasılsın", "hazır mısın")):
        return LocalReply(_status())
    if any(x in q for x in ("ne yapabiliyorsun", "yardım", "help", "komutlar")):
        return LocalReply(
            "API'siz yerel modda temel durum, yardım, tarih-saat, güvenli plan taslağı, "
            "hafıza ve görev yönlendirmesi yapabilirim. Gmail, canlı ses ve genel "
            "uzun sohbet için API veya yerel model gerekir."
        )
    if any(x in q for x in ("saat kaç", "tarih ne", "bugün hangi gün")):
        return LocalReply(datetime.now().strftime("Yerel saat ve tarih: %d.%m.%Y %H:%M"))
    if "api" in q and any(x in q for x in ("gerekiyor", "yok", "olmadan", "sil")):
        return LocalReply(
            "Temel yerel mod API istemez. Gemini API yalnızca genel yapay zekâ sohbeti, "
            "Gemini Live sesi ve bulut özellikleri için opsiyoneldir."
        )
    if any(x in q for x in ("plan yap", "planla", "adımlara ayır")):
        goal = re.sub(r"\b(plan yap|planla|adımlara ayır)\b", "", raw, flags=re.I).strip(" :")
        goal = goal or "verilen hedef"
        return LocalReply(
            f"API'siz plan taslağı — {goal}: 1) hedefi netleştir, 2) güvenli alt görevleri "
            "ayır, 3) dosya ve bağımlılıkları kontrol et, 4) test et, 5) sonucu kaydet. "
            "Dış hesap veya Gmail bağlantısı gereken adımda OAuth/izin gerekir."
        )
    if any(x in q for x in ("hafızanı", "hafızamı", "hatırlıyor musun", "konuşmaları")):
        return LocalReply(
            "Konuşma ve görev kayıtları yerel hafıza klasöründe tutulur. Belirli bir "
            "anı aramak için 'şunu hatırla' veya 'geçmişte ara: ...' şeklinde yaz."
        )

    return LocalReply(
        "Bu komut genel model veya harici bağlantı gerektiriyor. API'siz yerel beyin "
        "temel güvenli komutları çalıştırıyor; Gemini/yerel Ollama bağlanırsa bu "
        "isteği de işleyebilirim.",
        handled=False,
    )
