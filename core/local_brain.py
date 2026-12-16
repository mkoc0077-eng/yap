"""Local-first brain for JARVIS.

This module never calls a cloud API. If a local Ollama installation exists it
can use the local model through the localhost process; otherwise it provides a
small deterministic planner so core task orchestration, memory and status work
without credentials. Cloud models remain optional quality upgrades.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any


MODEL_PRIORITY = (
    "qwen3:32b",
    "qwen3:14b",
    "qwen3:8b",
    "qwen2.5:14b",
    "qwen2.5:7b",
    "llama3.1:8b",
)
DEFAULT_MODEL = os.environ.get("JARVIS_LOCAL_MODEL", "qwen3:8b")


def available() -> bool:
    return bool(shutil.which("ollama"))


def selected_model() -> str:
    """Use the strongest already-downloaded model without downloading silently."""
    requested = os.environ.get("JARVIS_LOCAL_MODEL", "").strip()
    if requested:
        return requested
    if not available():
        return DEFAULT_MODEL
    try:
        result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10, check=True)
        installed = {line.split()[0] for line in result.stdout.splitlines()[1:] if line.split()}
        for model in MODEL_PRIORITY:
            if model in installed or any(name.startswith(model + ":") for name in installed):
                return model
    except (OSError, subprocess.SubprocessError):
        pass
    return DEFAULT_MODEL


def _latest_user(turns: list[dict]) -> str:
    for turn in reversed(turns or []):
        if turn.get("role") == "user":
            return str(turn.get("text") or "").strip()
    return ""


def ask(system: str, turns: list[dict], decls: list[dict] | None = None) -> dict[str, Any]:
    """Return the same vendor-neutral shape as the cloud brain."""
    user = _latest_user(turns)
    memory_context = _memory_context()
    enriched_system = f"{system}\n\nKALICI HAFIZA:\n{memory_context}" if memory_context else system
    if available():
        result = _ollama(enriched_system, turns, decls)
        if result is not None:
            return result
    return {"text": _deterministic_reply(user, enriched_system), "calls": []}


def _memory_context() -> str:
    try:
        from memory.memory_manager import format_memory_for_prompt, load_memory
        return format_memory_for_prompt(load_memory())[:6000]
    except Exception:
        return ""


def status() -> dict[str, Any]:
    return {
        "mode": "local",
        "ollama_installed": available(),
        "model": selected_model(),
        "cloud_api_required": False,
        "recommended_models": list(MODEL_PRIORITY[:3]),
        "install_command": "ollama pull qwen3:8b",
        "note": "Ollama kurulmamışsa temel planlama ve durum yanıtları yerel kurallarla çalışır; güçlü beyin için önerilen model kurulmalıdır.",
    }


def _ollama(system: str, turns: list[dict], decls: list[dict] | None) -> dict[str, Any] | None:
    prompt = _prompt(system, turns, decls)
    try:
        completed = subprocess.run(
            ["ollama", "run", selected_model(), prompt],
            capture_output=True,
            text=True,
            timeout=180,
            check=True,
        )
        raw = completed.stdout.strip()
        if not raw:
            return None
        # Ask the local model for strict JSON; tolerate a markdown fence.
        raw = raw.removeprefix("```json").removesuffix("```").strip()
        value = json.loads(raw)
        if isinstance(value, dict) and isinstance(value.get("calls"), list):
            calls = []
            for index, call in enumerate(value["calls"]):
                if not isinstance(call, dict) or not call.get("name"):
                    continue
                args = call.get("args") or call.get("arguments") or {}
                calls.append({"id": call.get("id") or f"local_{index}", "name": str(call["name"]), "args": args, "sig": ""})
            return {"text": str(value.get("text") or ""), "calls": calls}
        return {"text": raw, "calls": []}
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, UnicodeError):
        return None


def _prompt(system: str, turns: list[dict], decls: list[dict] | None) -> str:
    history = "\n".join(f"{t.get('role')}: {t.get('text', '')}" for t in turns[-8:])
    tools = json.dumps(decls or [], ensure_ascii=False)[:30_000]
    return (
        "JARVIS yerel beyni. Dış API kullanma. Türkçe yanıt ver. "
        "Yalnızca verilen araç deklarasyonlarından uygun olanı kullan. "
        "Çıktıyı sadece JSON ver: {\"text\":\"...\",\"calls\":[]} . "
        f"\nSistem:\n{system}\nAraçlar:\n{tools}\nGeçmiş:\n{history}"
    )


def _deterministic_reply(user: str, system: str) -> str:
    text = user.casefold()
    if not user:
        return "Yerel JARVIS beyni hazır."
    if any(word in text for word in ("kota", "api", "apisız", "apisiz")):
        return "Yerel çalışma modu aktif. Temel görevler ve video montajı dış API olmadan çalışır; bulut AI yalnızca isteğe bağlıdır."
    if any(word in text for word in ("youtube", "video")):
        return "YouTube görevi yerel üretim moduna planlandı: senaryo, storyboard, kota gerektirmeyen MP4, önizleme ve kullanıcı onaylı yükleme."
    if any(word in text for word in ("hafıza", "hatırla", "hatirla", "kaydet")):
        return "İstek kalıcı hafızaya alınmak üzere planlandı; kayıt ve görev checkpointleri yerel diskte tutulur."
    if any(word in text for word in ("planla", "plan", "otomasyon", "kur", "oluştur", "olustur")):
        steps = _plan_steps(user)
        return "Yerel görev planı hazırlandı:\n" + "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))
    return (
        "Yerel JARVIS beyni isteği aldı ve görev planına dönüştürdü. "
        "Dış API olmadan dosya, hafıza, görev, planlama ve yerel medya işlemlerini sürdürebilirim."
    )


def _plan_steps(user: str) -> list[str]:
    """Offline fallback plan: explicit, inspectable and never claims completion."""
    text = user.casefold()
    steps = ["İsteği ve gerekli izinleri doğrula", "Görevi küçük checkpoint adımlarına böl"]
    if "youtube" in text or "video" in text:
        steps += ["Senaryo ve storyboard hazırla", "Yerel kota gerektirmeyen MP4 oluştur", "Önizleme için kaydet"]
    elif "müşteri" in text or "freelance" in text:
        steps += ["Müşteri isteğini taslakla", "Helal ve risk kontrolü yap", "Kullanıcı onayına gönder"]
    else:
        steps += ["Gerekli yerel araçları seç", "İşlemi yürüt ve sonucu doğrula"]
    steps += ["Hata olursa güvenli alternatif dene", "Tamamlanan adımları hafızaya kaydet"]
    return steps
