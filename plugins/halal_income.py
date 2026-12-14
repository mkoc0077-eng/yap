"""Helal gelir ön filtresi and local opportunity planner.

This plugin is deliberately advisory: it does not issue fatwas, place trades, or
promise income. It records ideas locally and flags categories that require review.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

try:
    from core.paths import data_dir
except ImportError:
    data_dir = lambda: Path(__file__).resolve().parent.parent

STATE_FILE = data_dir() / "memory" / "halal_income_plans.json"
FORBIDDEN = {
    "gambling", "betting", "casino", "alcohol", "pork", "drugs", "adult",
    "interest", "riba", "fraud", "fake reviews", "fake followers", "pyramid",
}
REVIEW = {"finance", "loan", "insurance", "crypto", "leverage", "weapons", "tobacco"}

PLUGIN = {
    "name": "halal_income",
    "description": "Screens income ideas for obvious prohibited categories and stores ethical income plans. Advisory only; no financial transactions.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "screen | add_plan | list | clear"},
            "idea": {"type": "STRING", "description": "Income idea or plan text."},
        },
        "required": [],
    },
}


def _load() -> list[str]:
    try:
        value = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []
    except Exception:
        return []


def _save(items: list[str]) -> bool:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(items[-100:], ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def screen_idea(idea: str) -> str:
    text = (idea or "").strip()
    lowered = text.casefold()
    blocked = sorted(word for word in FORBIDDEN if re.search(rf"\b{re.escape(word)}\b", lowered))
    review = sorted(word for word in REVIEW if re.search(rf"\b{re.escape(word)}\b", lowered))
    if blocked:
        return "Uygun değil: şu riskli kategori(ler) bulundu: " + ", ".join(blocked) + ". Bu fikir uygulanmadı."
    if review:
        return "Ön inceleme gerekli: " + ", ".join(review) + ". Hukuki ve güvenilir bir uzman değerlendirmesi olmadan gelir planı olarak onaylamıyorum."
    return "İlk ön filtreyi geçti; bu, helal olduğuna dair kesin hüküm değildir. Sözleşme, ürün, müşteri ve gelir kaynağı ayrıca incelenmeli."


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str(parameters.get("action") or "screen").strip().lower()
    idea = str(parameters.get("idea") or "").strip()
    if action == "screen":
        return screen_idea(idea) if idea else "İncelemek istediğin gelir fikrini yaz veya söyle."
    if action == "add_plan":
        if not idea:
            return "Kaydetmek için bir gelir planı gerekli."
        verdict = screen_idea(idea)
        if verdict.startswith("Uygun değil"):
            return verdict
        plans = _load()
        plans.append(idea[:500])
        if not _save(plans):
            return "Plan bu oturumda incelendi ancak diske kaydedilemedi."
        return "Plan kaydedildi. " + verdict
    if action == "list":
        plans = _load()
        return "Kayıtlı helal gelir planı yok." if not plans else "Kayıtlı planlar: " + " | ".join(f"{i+1}. {p}" for i, p in enumerate(plans))
    if action == "clear":
        return "Planlar temizlenemedi." if not _save([]) else "Helal gelir planları temizlendi."
    return "Geçersiz işlem. screen, add_plan, list veya clear kullan."
