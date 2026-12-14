"""Safe capability discovery and improvement queue for JARVIS.

The assistant may inspect its environment and record improvement proposals. It
never executes generated code, installs packages, or changes external accounts
without an explicit user action.
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app_paths import data_path


CAPABILITIES = {
    "gemini_live_voice": {
        "label": "Gemini Live sesli konuşma",
        "kind": "external",
        "requires": ["google.genai", "pyaudio", "GEMINI_API_KEY"],
    },
    "ollama_text": {
        "label": "Ollama yerel yazılı sohbet",
        "kind": "local",
        "requires": ["ollama_server"],
    },
    "screen_analysis": {
        "label": "Aktif pencere ekran analizi",
        "kind": "device",
        "requires": ["mss", "GEMINI_API_KEY"],
    },
    "webcam_analysis": {
        "label": "Webcam analizi",
        "kind": "device",
        "requires": ["cv2", "GEMINI_API_KEY"],
    },
    "phone_bridge": {
        "label": "Telefon-WebSocket köprüsü",
        "kind": "network",
        "requires": ["fastapi", "websockets"],
    },
    "youtube_public_report": {
        "label": "YouTube herkese açık kanal raporu",
        "kind": "external",
        "requires": ["internet"],
    },
    "unity_builder": {
        "label": "Unity proje ve sahne üretimi",
        "kind": "device",
        "requires": ["unity_editor"],
    },
    "business_growth": {
        "label": "Business Growth araçları",
        "kind": "external",
        "requires": ["account_or_api_permission"],
    },
}


def _state_path() -> Path:
    return data_path("memory", "improvement_queue.json")


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _ollama_available() -> bool:
    return bool(shutil.which("ollama"))


def _key_present() -> bool:
    value = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(value and value.lower() not in {"none", "null", "your_api_key"})


def detect_capabilities() -> dict[str, dict[str, Any]]:
    """Return a truthful local snapshot without exposing credentials."""
    result: dict[str, dict[str, Any]] = {}
    for name, spec in CAPABILITIES.items():
        checks: dict[str, bool] = {}
        for requirement in spec["requires"]:
            if requirement == "GEMINI_API_KEY":
                checks[requirement] = _key_present()
            elif requirement == "ollama_server":
                checks[requirement] = _ollama_available()
            elif requirement == "unity_editor":
                checks[requirement] = any(
                    shutil.which(candidate)
                    for candidate in ("Unity", "Unity.exe", "unity-editor")
                )
            elif requirement == "internet":
                checks[requirement] = True
            elif requirement == "account_or_api_permission":
                checks[requirement] = False
            else:
                checks[requirement] = _module_available(requirement)
        if all(checks.values()):
            status = "available_locally"
        elif any(checks.values()):
            status = "partially_available"
        else:
            status = "not_verified"
        result[name] = {
            "label": spec["label"],
            "kind": spec["kind"],
            "status": status,
            "checks": checks,
        }
    return result


def queue_improvement(title: str, reason: str, priority: str = "normal") -> dict[str, Any]:
    """Record a proposal; duplicates are merged and never executed automatically."""
    title = str(title or "").strip()
    reason = str(reason or "").strip()
    if not title or not reason:
        raise ValueError("Geliştirme başlığı ve gerekçesi boş olamaz")
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": []}
    except (OSError, json.JSONDecodeError):
        state = {"items": []}
    items = state.setdefault("items", [])
    for item in items:
        if item.get("title") == title:
            item["reason"] = reason
            item["priority"] = priority
            item["updated_at"] = datetime.now(timezone.utc).isoformat()
            break
    else:
        items.append({
            "title": title,
            "reason": reason,
            "priority": priority,
            "status": "proposed",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return items[-1] if items else {}


def improvement_report() -> str:
    snapshot = detect_capabilities()
    lines = [f"JARVIS yetenek raporu — {platform.system()} {platform.release()}"]
    for item in snapshot.values():
        lines.append(f"- {item['label']}: {item['status']}")
    lines.append("Geliştirme kuyruğu yalnızca öneri kaydeder; kod, paket veya hesap işlemi kendiliğinden çalıştırılmaz.")
    return "\n".join(lines)
