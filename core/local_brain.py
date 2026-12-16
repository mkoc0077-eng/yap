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
    if available():
        result = _ollama(system, turns, decls)
        if result is not None:
            return result
    return {"text": _deterministic_reply(user, system), "calls": []}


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
            return {"text": str(value.get("text") or ""), "calls": value["calls"]}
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
    return (
        "Yerel JARVIS beyni isteği aldı ve görev planına dönüştürdü. "
        "Dış API olmadan dosya, hafıza, görev, planlama ve yerel medya işlemlerini sürdürebilirim."
    )
