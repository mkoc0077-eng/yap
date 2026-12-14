"""Business Growth planner with honest local state and no fake execution."""
from __future__ import annotations

import json
from pathlib import Path

try:
    from core.paths import data_dir
except ImportError:
    data_dir = lambda: Path(__file__).resolve().parent.parent

STATE_FILE = data_dir() / "memory" / "business_growth.json"
PLUGIN = {
    "name": "business_growth",
    "description": "Creates and tracks practical business growth goals and tasks. It never claims a sale, upload, ad, or account action succeeded without a connected tool result.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "add_goal | add_task | list | complete | clear"},
            "text": {"type": "STRING", "description": "Goal or task text."},
            "index": {"type": "INTEGER", "description": "1-based item number for complete."},
        },
        "required": [],
    },
}


def _load() -> dict:
    try:
        value = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {"goals": [], "tasks": []}
    except Exception:
        return {"goals": [], "tasks": []}


def _save(value: dict) -> bool:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str(parameters.get("action") or "list").lower().strip()
    text = str(parameters.get("text") or "").strip()
    state = _load()
    if action in {"add_goal", "add_task"}:
        if not text:
            return "Kaydetmek için bir hedef veya görev gerekli."
        bucket = "goals" if action == "add_goal" else "tasks"
        state[bucket].append({"text": text[:500], "done": False})
        if not _save(state):
            return "Bu oturumda hazırlandı ancak kalıcı olarak kaydedilemedi."
        return f"Business Growth {('hedefi' if bucket == 'goals' else 'görevi')} kaydedildi: {text}"
    if action == "complete":
        try:
            index = int(parameters.get("index")) - 1
        except (TypeError, ValueError):
            return "Tamamlanacak görev numarasını belirt."
        items = state["tasks"]
        if not 0 <= index < len(items):
            return "Bu numarada bir görev yok."
        items[index]["done"] = True
        if not _save(state):
            return "Görev bu oturumda tamamlandı ancak kaydedilemedi."
        return f"Görev tamamlandı: {items[index]['text']}"
    if action == "clear":
        return "Business Growth kayıtları temizlenemedi." if not _save({"goals": [], "tasks": []}) else "Business Growth kayıtları temizlendi."
    if action == "list":
        goals = state.get("goals", [])
        tasks = state.get("tasks", [])
        if not goals and not tasks:
            return "Henüz Business Growth hedefi veya görevi yok."
        g = "Hedefler: " + "; ".join(x["text"] for x in goals) if goals else "Hedef yok."
        t = "Görevler: " + "; ".join(("[x] " if x.get("done") else "[ ] ") + x["text"] for x in tasks) if tasks else "Görev yok."
        return g + " | " + t
    return "Geçersiz işlem. add_goal, add_task, list, complete veya clear kullan."
