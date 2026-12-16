"""Approval-aware freelance and halal-income workflow for JARVIS.

The plugin helps the user find, understand and prepare freelance work. It never
contacts a client, accepts a contract, spends money or claims a religious ruling
by itself. The final external message is stored as ``ready_to_send`` only after
the user explicitly approves the draft.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    from core.runtime_paths import PATHS
    STATE_FILE = PATHS.memory_dir / "halal_income_state.json"
except Exception:
    STATE_FILE = Path(__file__).resolve().parent.parent / "memory" / "halal_income_state.json"

try:
    from core.venture_engine import evaluate_opportunity
except Exception:
    evaluate_opportunity = None

_NS = "halal_income"
FORBIDDEN = {
    "gambling", "betting", "casino", "kumar", "bahis", "alcohol", "alkol",
    "pork", "domuz", "drugs", "uyuşturucu", "adult", "porn", "interest",
    "riba", "faiz", "fraud", "dolandırıcılık", "fake reviews", "sahte yorum",
    "fake followers", "sahte takipçi", "pyramid", "ponzi", "saadet zinciri",
    "phishing", "korsan", "pirat",
}
REVIEW = {"finance", "loan", "kredi", "insurance", "sigorta", "crypto", "kaldıraç", "leverage", "weapons", "silah", "tobacco", "tütün"}

PLUGIN = {
    "name": _NS,
    "description": (
        "Helal/meşru freelance danışmanı: müşteri ve talep kaydı, iş planı, "
        "teslim taslağı, günlük görev ve gelir günlüğü üretir. Kullanıcı onayı "
        "olmadan müşteriyle iletişim kurmaz, sözleşme kabul etmez ve para hareketi yapmaz."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "status | screen | set_goal | add_plan | list_plans | daily_tasks | complete_task | add_earning | list_earnings | onboard_client | list_clients | intake_request | list_requests | draft_delivery | list_drafts | approve_delivery | delivery_status | report"},
            "idea": {"type": "STRING", "description": "Gelir fikri veya iş konusu."},
            "client_id": {"type": "STRING", "description": "Müşteri kaydının ID'si."},
            "request_id": {"type": "STRING", "description": "Müşteri talebinin ID'si."},
            "client_name": {"type": "STRING", "description": "Müşteri adı veya şirketi."},
            "contact": {"type": "STRING", "description": "İletişim bilgisi; yalnızca kullanıcı verdiğinde kaydedilir."},
            "request": {"type": "STRING", "description": "Müşterinin istediği iş veya ilan metni."},
            "draft_id": {"type": "STRING", "description": "Taslak ID'si."},
            "skills": {"type": "STRING", "description": "Kullanıcının becerileri."},
            "amount": {"type": "NUMBER", "description": "Gerçekleşen kazanç."},
            "currency": {"type": "STRING", "description": "TRY, USD, EUR veya GBP."},
            "note": {"type": "STRING", "description": "Not."},
            "index": {"type": "INTEGER", "description": "Günlük görev numarası."},
            "goal_monthly": {"type": "NUMBER", "description": "Aylık hedef."},
        },
        "required": [],
    },
}

PLUGIN_SETTINGS = {
    "namespace": _NS,
    "title": "HELAL GELİR VE FREELANCE",
    "fields": [
        {"key": "monthly_goal", "label": "Aylık gelir hedefi", "type": "text", "placeholder": "25000"},
        {"key": "currency", "label": "Para birimi", "type": "choice", "options": ["TRY", "USD", "EUR", "GBP"], "default": "TRY"},
        {"key": "skills", "label": "Beceriler", "type": "text", "placeholder": "Python, web, çeviri, video edit"},
    ],
}


def _empty() -> dict[str, Any]:
    return {"clients": [], "requests": [], "drafts": [], "plans": [], "tasks": [], "earnings": [], "goal_monthly": None, "currency": "TRY", "updated": None}


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        state = _empty()
        if isinstance(data, dict):
            state.update(data)
        for key in ("clients", "requests", "drafts", "plans", "tasks", "earnings"):
            if not isinstance(state.get(key), list):
                state[key] = []
        return state
    except Exception:
        return _empty()


def _save(state: dict[str, Any]) -> bool:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        state["updated"] = datetime.now().isoformat(timespec="seconds")
        for key, limit in (("clients", 100), ("requests", 200), ("drafts", 200), ("plans", 100), ("tasks", 200), ("earnings", 300)):
            state[key] = state.get(key, [])[-limit:]
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(STATE_FILE)
        return True
    except OSError:
        return False


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def screen_idea(text: str) -> str:
    text = str(text or "").strip()
    if not text:
        return "İncelenecek fikir veya müşteri talebi gerekli."
    lowered = text.casefold()
    blocked = sorted(term for term in FORBIDDEN if re.search(rf"\b{re.escape(term)}\b", lowered))
    review = sorted(term for term in REVIEW if re.search(rf"\b{re.escape(term)}\b", lowered))
    if blocked:
        return "Uygun değil; riskli kategori bulundu: " + ", ".join(blocked) + ". Kayıt oluşturulmadı."
    if review:
        return "Ön inceleme gerekli: " + ", ".join(review) + ". Hukuk ve yetkin danışman kontrolü gerekir."
    return "İlk ön filtre geçti; bu kesin helal hükmü değildir. Ürün, sözleşme, müşteri ve gelir kaynağı ayrıca incelenmeli."


def _find(items: list[dict], item_id: str) -> dict | None:
    return next((item for item in items if item.get("id") == item_id), None)


def _draft_for(client: dict, request: dict, skills: str) -> str:
    skill_line = skills.strip() or "ilgili teknik ve iletişim becerilerim"
    return (
        f"Konu: {request['text'][:160]}\n\n"
        f"Merhaba {client.get('name') or ''},\n\n"
        "İhtiyacınızı inceledim. " + skill_line + " ile bu çalışmayı hazırlayabilirim.\n\n"
        "Önerilen çalışma akışı:\n"
        "1) Kapsamı ve başarı ölçütünü netleştirme\n"
        "2) Ara teslim/checkpoint paylaşma\n"
        "3) Son teslim ve kısa kullanım notu\n\n"
        "Teslim tarihi, kapsam, revizyon sayısı ve bütçeyi sizinle netleştirmeden kesin söz vermiyorum.\n\n"
        "[TASLAK — JARVIS bunu kendiliğinden göndermez. Kullanıcı kontrolü bekleniyor.]"
    )


def _today_tasks(state: dict) -> list[dict]:
    today = date.today().isoformat()
    existing = [t for t in state["tasks"] if t.get("date") == today]
    if existing:
        return existing
    texts = [
        "1 müşteri veya ilan talebini kaydet ve helal/risk ön filtresinden geçir.",
        "Bir müşteri talebi için kapsam ve başarı ölçütü taslağı hazırla.",
        "Bir teslim taslağını JARVIS’e kontrol ettir; göndermeden önce kendin incele.",
        "Portföyde bir örnek işi güncelle.",
    ]
    made = [{"id": _id("task"), "text": text, "date": today, "done": False} for text in texts]
    state["tasks"].extend(made)
    return made


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str(parameters.get("action") or "status").strip().lower()
    state = _load()
    idea = str(parameters.get("idea") or "").strip()
    request_text = str(parameters.get("request") or idea).strip()
    client_id = str(parameters.get("client_id") or "").strip()
    skills = str(parameters.get("skills") or "").strip()

    if action == "screen":
        return screen_idea(idea or request_text)

    if action == "onboard_client":
        if not parameters.get("client_name"):
            return "Müşteri adı/şirketi gerekli."
        record = {"id": _id("client"), "name": str(parameters["client_name"])[:160], "contact": str(parameters.get("contact") or "")[:300], "status": "active", "created": datetime.now().isoformat(timespec="seconds")}
        state["clients"].append(record)
        _save(state)
        return f"Müşteri kaydedildi: {record['name']} ({record['id']}). JARVIS bu kişiye kendiliğinden yazmayacak."

    if action == "list_clients":
        return "Kayıtlı müşteri yok." if not state["clients"] else "\n".join(f"{c['id']} — {c['name']} — {c.get('status', 'active')}" for c in state["clients"][-30:])

    if action == "intake_request":
        client = _find(state["clients"], client_id)
        if not client:
            return "Önce client_id ile müşteriyi kaydet veya doğru client_id ver."
        if not request_text:
            return "Müşterinin istediği işi request alanında yaz."
        verdict = screen_idea(request_text)
        if verdict.startswith("Uygun değil"):
            return verdict
        item = {"id": _id("req"), "client_id": client_id, "text": request_text[:4000], "status": "new", "screening": verdict, "created": datetime.now().isoformat(timespec="seconds")}
        state["requests"].append(item)
        _save(state)
        return f"Talep kaydedildi: {item['id']}. Ön filtre: {verdict}"

    if action == "list_requests":
        return "Kayıtlı müşteri talebi yok." if not state["requests"] else "\n".join(f"{r['id']} — {r['status']} — {r['text'][:180]}" for r in state["requests"][-30:])

    if action == "draft_delivery":
        req = _find(state["requests"], str(parameters.get("request_id") or ""))
        if not req:
            return "draft_delivery için request_id gerekli. Önce list_requests kullan."
        client = _find(state["clients"], req["client_id"])
        if not client:
            return "Talebin müşterisi bulunamadı; taslak oluşturulmadı."
        draft = {"id": _id("draft"), "request_id": req["id"], "client_id": client["id"], "text": _draft_for(client, req, skills), "status": "awaiting_user_review", "created": datetime.now().isoformat(timespec="seconds")}
        state["drafts"].append(draft)
        req["status"] = "drafted"
        _save(state)
        return f"Teslim/teklif taslağı hazırlandı: {draft['id']}\n\n{draft['text']}\n\nKontrolün olmadan müşteriye iletilmez."

    if action == "list_drafts":
        return "Taslak yok." if not state["drafts"] else "\n".join(f"{d['id']} — {d['status']} — {d['text'][:120].replace(chr(10), ' ')}" for d in state["drafts"][-30:])

    if action == "approve_delivery":
        draft = _find(state["drafts"], str(parameters.get("draft_id") or ""))
        if not draft:
            return "draft_id gerekli."
        draft["status"] = "ready_to_send"
        draft["approved_at"] = datetime.now().isoformat(timespec="seconds")
        _save(state)
        return "Taslak senin onayınla hazırlandı. Müşteriye otomatik gönderilmedi; platformda gönder tuşuna basman gerekiyor."

    if action == "delivery_status":
        draft = _find(state["drafts"], str(parameters.get("draft_id") or ""))
        if not draft:
            return "draft_id gerekli."
        return f"Taslak durumu: {draft['status']}. JARVIS dışarıya mesaj gönderme işlemini kendisi yapmaz."

    if action == "daily_tasks":
        tasks = _today_tasks(state)
        _save(state)
        return "Bugünkü freelance görevleri:\n" + "\n".join(f"{i+1}. [{'x' if t.get('done') else ' '}] {t['text']}" for i, t in enumerate(tasks))

    if action == "complete_task":
        try:
            index = int(parameters.get("index")) - 1
        except (TypeError, ValueError):
            return "Görev numarası gerekli."
        tasks = _today_tasks(state)
        if not 0 <= index < len(tasks):
            return "Bu numarada görev yok."
        tasks[index]["done"] = True
        _save(state)
        return "Görev tamamlandı: " + tasks[index]["text"]

    if action == "add_earning":
        try:
            amount = float(parameters.get("amount"))
        except (TypeError, ValueError):
            return "Gerçekleşen kazancı sayı olarak ver."
        if amount <= 0:
            return "Kazanç sıfırdan büyük olmalı."
        currency = str(parameters.get("currency") or state.get("currency") or "TRY").upper()
        state["earnings"].append({"id": _id("earn"), "amount": amount, "currency": currency, "note": str(parameters.get("note") or idea)[:300], "at": datetime.now().isoformat(timespec="seconds")})
        _save(state)
        return f"Gerçekleşen kazanç kaydedildi: {amount:.2f} {currency}. JARVIS para transferi yapmadı."

    if action == "set_goal":
        try:
            goal = float(parameters.get("goal_monthly"))
        except (TypeError, ValueError):
            return "Aylık hedefi sayı olarak ver."
        if goal <= 0:
            return "Hedef sıfırdan büyük olmalı."
        state["goal_monthly"] = goal
        state["currency"] = str(parameters.get("currency") or state.get("currency") or "TRY").upper()
        _save(state)
        return f"Aylık hedef kaydedildi: {goal:.0f} {state['currency']}. Bu garanti değil, planlama hedefidir."

    if action in {"add_plan", "list_plans"}:
        if action == "list_plans":
            return "Plan yok." if not state["plans"] else "\n".join(f"{i+1}. {p.get('text', '')}" for i, p in enumerate(state["plans"][-20:]))
        verdict = screen_idea(idea)
        if verdict.startswith("Uygun değil"):
            return verdict
        state["plans"].append({"id": _id("plan"), "text": idea[:500], "verdict": verdict, "created": datetime.now().isoformat(timespec="seconds")})
        _save(state)
        return "Plan kaydedildi. " + verdict

    if action == "report":
        return f"Freelance durumu: {len(state['clients'])} müşteri, {len(state['requests'])} talep, {len(state['drafts'])} taslak, {len(state['earnings'])} kazanç kaydı. Hazır gönderimler: {sum(1 for d in state['drafts'] if d.get('status') == 'ready_to_send')}."

    if action == "status":
        return f"Helal freelance modu aktif: {len(state['clients'])} müşteri, {len(state['requests'])} talep, {len(state['drafts'])} taslak. Akış: müşteri → talep → taslak → senin onayın → gönderilmeye hazır. Otomatik müşteri mesajı ve para işlemi yok."

    return "Geçersiz işlem. status, onboard_client, intake_request, draft_delivery, approve_delivery, list_requests, list_drafts, daily_tasks, add_earning veya report kullan."
