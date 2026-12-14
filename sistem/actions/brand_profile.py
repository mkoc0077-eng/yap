"""Private local brand onboarding profile; writes only details the user provides."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_FIELDS = ("brand_name", "niche", "products", "audience", "country", "currency", "goal", "monthly_budget", "brand_voice", "website", "notes")
_LABELS = {
    "brand_name": "Marka", "niche": "Sektör/niş", "products": "Ürün/hizmet", "audience": "Hedef kitle",
    "country": "Hedef ülke", "currency": "Para birimi", "goal": "İlk hedef", "monthly_budget": "Aylık bütçe aralığı",
    "brand_voice": "Marka dili", "website": "Web sitesi", "notes": "Notlar",
}


def profile_path() -> Path:
    override = os.environ.get("JARVIS_BRAND_PROFILE")
    if override:
        return Path(override).expanduser()
    try:
        from app_paths import data_path
        return data_path("growth", "brand_profile.json")
    except Exception:
        return Path(__file__).resolve().parents[1] / "growth" / "brand_profile.json"


def load_profile() -> dict[str, Any]:
    path = profile_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {field: data.get(field, "") for field in _FIELDS} if isinstance(data, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {field: "" for field in _FIELDS}


def save_profile(values: dict[str, Any]) -> dict[str, Any]:
    profile = load_profile()
    for field in _FIELDS:
        value = values.get(field)
        if value is not None and str(value).strip():
            profile[field] = str(value).strip()[:2000]
    path = profile_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        if os.name != "nt":
            os.chmod(path, 0o600)
    except OSError:
        pass
    return profile


def format_profile(profile: dict[str, Any]) -> str:
    filled = [(label, profile.get(key, "")) for key, label in _LABELS.items() if str(profile.get(key, "")).strip()]
    if not filled:
        return ("Marka profili henüz boş. Jarvis, bilgileri uydurmak yerine kullanıcıya sırayla şu 5 şeyi sorabilir: "
                "(1) ne satıyor/üretmek istiyor, (2) kime satıyor, (3) hangi ülkede, (4) büyüme hedefi ne, (5) ücretli reklam/video bütçesi var mı? "
                f"Yanıt verilince yerel profili doldurabilir. Dosya: {profile_path()}")
    lines = ["Yerel marka profili (yalnızca kullanıcının verdiği bilgiler):"]
    lines.extend(f"• {label}: {value}" for label, value in filled)
    lines.append(f"Profil dosyası: {profile_path()}")
    return "\n".join(lines)


def run_brand_profile(args: dict[str, Any]) -> str:
    action = str(args.get("action", "show") or "show").lower()
    if action == "save":
        return format_profile(save_profile(args))
    if action == "show":
        return format_profile(load_profile())
    return "brand_profile action show/save olmalı."
