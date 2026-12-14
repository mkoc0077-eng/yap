"""Local-only SQLite storage for JARVIS growth workflows (no credentials stored here)."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def database_path() -> Path:
    override = os.environ.get("JARVIS_GROWTH_DB")
    if override:
        return Path(override).expanduser()
    try:
        from app_paths import data_path
        return data_path("growth", "growth.sqlite3")
    except Exception:
        return Path(__file__).resolve().parents[1] / "growth" / "growth.sqlite3"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, niche TEXT DEFAULT '', currency TEXT DEFAULT 'TRY',
            sale_price REAL, product_cost REAL, shipping_cost REAL DEFAULT 0, ad_cost REAL DEFAULT 0,
            platform_fee_rate REAL DEFAULT 0, other_costs REAL DEFAULT 0, competitor_price REAL,
            profit REAL, margin_percent REAL, source TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS content_items (
            id TEXT PRIMARY KEY, platform TEXT NOT NULL, title TEXT NOT NULL, product TEXT DEFAULT '',
            hook TEXT DEFAULT '', caption TEXT DEFAULT '', hashtags TEXT DEFAULT '', script TEXT DEFAULT '',
            scheduled_at TEXT DEFAULT '', status TEXT DEFAULT 'draft', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS leads (
            id TEXT PRIMARY KEY, organization TEXT DEFAULT '', name TEXT DEFAULT '', email TEXT DEFAULT '',
            platform TEXT DEFAULT '', profile_url TEXT DEFAULT '', source TEXT DEFAULT '', stage TEXT DEFAULT 'new',
            notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT DEFAULT '', description TEXT DEFAULT '',
            industry TEXT DEFAULT '', target_market TEXT DEFAULT '', audience TEXT DEFAULT '',
            opportunity_types TEXT DEFAULT 'partnership,investment,licensing,rental',
            business_model TEXT DEFAULT '', stage TEXT DEFAULT 'idea', proof_points TEXT DEFAULT '',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS opportunities (
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL, organization TEXT NOT NULL,
            opportunity_type TEXT NOT NULL, summary TEXT NOT NULL, source_url TEXT NOT NULL,
            contact_url TEXT DEFAULT '', contact_email TEXT DEFAULT '', fit_score INTEGER DEFAULT 0,
            stage TEXT DEFAULT 'new', notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS sales (
            id TEXT PRIMARY KEY, channel TEXT DEFAULT '', amount REAL NOT NULL, currency TEXT DEFAULT 'TRY',
            sale_date TEXT DEFAULT '', note TEXT DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pending_actions (
            id TEXT PRIMARY KEY, action_type TEXT NOT NULL, payload_json TEXT NOT NULL,
            preview TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL, result TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage);
        CREATE INDEX IF NOT EXISTS idx_projects_updated ON projects(updated_at);
        CREATE INDEX IF NOT EXISTS idx_opportunities_project ON opportunities(project_id, stage);
        CREATE INDEX IF NOT EXISTS idx_content_schedule ON content_items(scheduled_at);
    """)
    try:
        if os.name != "nt":
            os.chmod(path, 0o600)
            os.chmod(path.parent, 0o700)
    except OSError:
        pass
    return conn


def save_product(data: dict[str, Any]) -> str:
    product_id = str(data.get("id") or uuid.uuid4().hex[:12])
    fields = ("name", "niche", "currency", "sale_price", "product_cost", "shipping_cost", "ad_cost", "platform_fee_rate", "other_costs", "competitor_price", "profit", "margin_percent", "source", "notes")
    values = [data.get(key) for key in fields]
    values[0] = str(values[0] or "").strip()
    if not values[0]:
        raise ValueError("Ürün adı boş olamaz.")
    values[2] = str(values[2] or "TRY").upper()
    values[5] = float(values[5] or 0)
    values[6] = float(values[6] or 0)
    values[7] = float(values[7] or 0)
    values[8] = float(values[8] or 0)
    values[12] = str(values[12] or "manual")
    values[13] = str(values[13] or "")
    with connect() as conn:
        conn.execute(
            f"INSERT OR REPLACE INTO products (id, {','.join(fields)}, created_at) VALUES ({','.join('?' for _ in range(len(fields)+2))})",
            [product_id, *values, _now()],
        )
    return product_id


def list_products(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY created_at DESC LIMIT ?", (max(1, min(int(limit), 100)),)).fetchall()
    return [dict(row) for row in rows]


def save_content(data: dict[str, Any]) -> str:
    content_id = str(data.get("id") or uuid.uuid4().hex[:12])
    fields = ("platform", "title", "product", "hook", "caption", "hashtags", "script", "scheduled_at", "status")
    values = [str(data.get(key) or "") for key in fields]
    values[0] = values[0] or "draft"
    values[1] = values[1] or "İçerik taslağı"
    values[8] = values[8] or "draft"
    with connect() as conn:
        conn.execute(
            f"INSERT OR REPLACE INTO content_items (id, {','.join(fields)}, created_at) VALUES ({','.join('?' for _ in range(len(fields)+2))})",
            [content_id, *values, _now()],
        )
    return content_id


def list_content(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM content_items ORDER BY created_at DESC LIMIT ?", (max(1, min(int(limit), 100)),)).fetchall()
    return [dict(row) for row in rows]


def save_lead(data: dict[str, Any]) -> str:
    lead_id = str(data.get("id") or uuid.uuid4().hex[:12])
    now = _now()
    fields = ("organization", "name", "email", "platform", "profile_url", "source", "stage", "notes")
    values = [str(data.get(key) or "").strip() for key in fields]
    values[6] = values[6] or "new"
    if not values[0] and not values[1] and not values[4]:
        raise ValueError("Lead için kişi, kurum veya profil bağlantısından en az biri gerekli.")
    with connect() as conn:
        conn.execute(
            f"INSERT OR REPLACE INTO leads (id, {','.join(fields)}, created_at, updated_at) VALUES ({','.join('?' for _ in range(len(fields)+3))})",
            [lead_id, *values, now, now],
        )
    return lead_id


def list_leads(stage: str = "", limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        if stage:
            rows = conn.execute("SELECT * FROM leads WHERE stage=? ORDER BY updated_at DESC LIMIT ?", (stage, max(1, min(int(limit), 100)))).fetchall()
        else:
            rows = conn.execute("SELECT * FROM leads ORDER BY updated_at DESC LIMIT ?", (max(1, min(int(limit), 100)),)).fetchall()
    return [dict(row) for row in rows]


def save_project(data: dict[str, Any]) -> str:
    project_id = str(data.get("id") or uuid.uuid4().hex[:12]).strip()
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Proje adı gerekli.")
    fields = ("name", "url", "description", "industry", "target_market", "audience",
              "opportunity_types", "business_model", "stage", "proof_points")
    values = [str(data.get(key) or "").strip() for key in fields]
    raw_types = data.get("opportunity_types", "")
    if isinstance(raw_types, (list, tuple, set)):
        values[6] = ",".join(str(item).strip() for item in raw_types if str(item).strip())
    values[0] = name[:160]
    if values[1]:
        from urllib.parse import urlsplit
        parsed = urlsplit(values[1])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Proje bağlantısı sorgu/fragment içermeyen herkese açık HTTPS URL'si olmalı; gizli admin/token bağlantısı koyma.")
    limits = {1: 2048, 2: 4000, 3: 160, 4: 240, 5: 500, 6: 120,
              7: 320, 8: 40, 9: 2000}
    for index, maximum in limits.items():
        values[index] = values[index][:maximum]
    allowed_types = {"partnership", "investment", "licensing", "rental"}
    requested_types = [item.strip().lower() for item in values[6].split(",") if item.strip()]
    if not requested_types:
        requested_types = ["partnership", "investment", "licensing", "rental"]
    invalid = sorted(set(requested_types) - allowed_types)
    if invalid:
        raise ValueError("Fırsat türleri partnership, investment, licensing, rental olmalı.")
    values[6] = ",".join(dict.fromkeys(requested_types))
    values[8] = values[8] or "idea"
    now = _now()
    with connect() as conn:
        conn.execute(
            f"INSERT INTO projects (id, {','.join(fields)}, created_at, updated_at) "
            f"VALUES ({','.join('?' for _ in range(len(fields)+3))}) "
            f"ON CONFLICT(id) DO UPDATE SET "
            + ",".join(f"{field}=excluded.{field}" for field in fields)
            + ", updated_at=excluded.updated_at",
            [project_id, *values, now, now],
        )
    return project_id


def get_project(project_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (str(project_id).strip(),)).fetchone()
    return dict(row) if row else None


def update_project_description_if_empty(project_id: str, description: str) -> bool:
    text = str(description or "").strip()
    if not text:
        return False
    with connect() as conn:
        cur = conn.execute(
            "UPDATE projects SET description=?, updated_at=? WHERE id=? AND TRIM(COALESCE(description,''))=''",
            (text[:4000], _now(), str(project_id).strip()),
        )
    return cur.rowcount == 1


def list_projects(limit: int = 30) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?",
                            (max(1, min(int(limit), 100)),)).fetchall()
    return [dict(row) for row in rows]


def save_opportunity(data: dict[str, Any]) -> str:
    project_id = str(data.get("project_id") or "").strip()
    if not project_id or not get_project(project_id):
        raise ValueError("Önce geçerli bir portföy projesi kaydet.")
    organization = str(data.get("organization") or "").strip()
    summary = str(data.get("summary") or "").strip()
    if not organization or not summary:
        raise ValueError("Kurum ve kaynakla desteklenen fırsat özeti gerekli.")
    opportunity_type = str(data.get("opportunity_type") or "").strip().lower()
    if opportunity_type not in {"partnership", "investment", "licensing", "rental"}:
        raise ValueError("Fırsat türü partnership, investment, licensing veya rental olmalı.")
    source_url = str(data.get("source_url") or "").strip()
    from urllib.parse import urlsplit
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Adayı kaydetmek için herkese açık kaynak HTTPS URL'si zorunlu.")
    contact_url = str(data.get("contact_url") or "").strip()
    if contact_url:
        contact = urlsplit(contact_url)
        if contact.scheme != "https" or not contact.hostname or contact.username or contact.password:
            raise ValueError("İletişim bağlantısı geçerli HTTPS URL'si olmalı.")
    email = str(data.get("contact_email") or "").strip()
    if email and ("@" not in email or len(email) > 254):
        raise ValueError("İş iletişim e-postası biçimi geçerli görünmüyor.")
    try:
        fit_score = max(0, min(100, int(data.get("fit_score", 0) or 0)))
    except (TypeError, ValueError):
        raise ValueError("fit_score 0–100 arasında tam sayı olmalı.") from None
    stage = str(data.get("stage") or "new").strip().lower()
    if stage not in {"new", "qualified", "contacted", "proposal", "won", "lost", "follow_up"}:
        raise ValueError("Geçersiz fırsat aşaması.")
    opportunity_id = str(data.get("id") or uuid.uuid4().hex[:12]).strip()
    now = _now()
    fields = ("project_id", "organization", "opportunity_type", "summary", "source_url",
              "contact_url", "contact_email", "fit_score", "stage", "notes")
    values = [project_id, organization[:200], opportunity_type, summary[:3000], source_url[:2048],
              contact_url[:2048], email, fit_score, stage, str(data.get("notes") or "")[:2000]]
    with connect() as conn:
        conn.execute(
            f"INSERT INTO opportunities (id, {','.join(fields)}, created_at, updated_at) "
            f"VALUES ({','.join('?' for _ in range(len(fields)+3))})",
            [opportunity_id, *values, now, now],
        )
    return opportunity_id


def list_opportunities(project_id: str = "", stage: str = "", limit: int = 50) -> list[dict[str, Any]]:
    clauses, params = [], []
    if project_id:
        clauses.append("project_id=?")
        params.append(str(project_id).strip())
    if stage:
        clauses.append("stage=?")
        params.append(str(stage).strip())
    sql = "SELECT * FROM opportunities" + (" WHERE " + " AND ".join(clauses) if clauses else "")
    sql += " ORDER BY fit_score DESC, updated_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 100)))
    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def update_opportunity_stage(opportunity_id: str, stage: str) -> bool:
    allowed = {"new", "qualified", "contacted", "proposal", "won", "lost", "follow_up"}
    if stage not in allowed:
        raise ValueError("Aşama new/qualified/contacted/proposal/won/lost/follow_up olmalı.")
    with connect() as conn:
        cur = conn.execute("UPDATE opportunities SET stage=?, updated_at=? WHERE id=?",
                           (stage, _now(), str(opportunity_id).strip()))
    return cur.rowcount > 0


def update_lead_stage(lead_id: str, stage: str) -> bool:
    allowed = {"new", "contacted", "qualified", "proposal", "won", "lost", "follow_up"}
    if stage not in allowed:
        raise ValueError("Aşama new/contacted/qualified/proposal/won/lost/follow_up olmalı.")
    with connect() as conn:
        cur = conn.execute("UPDATE leads SET stage=?, updated_at=? WHERE id=?", (stage, _now(), str(lead_id)))
    return cur.rowcount > 0


def save_sale(amount: float, currency: str = "TRY", channel: str = "manual", sale_date: str = "", note: str = "") -> str:
    if amount < 0:
        raise ValueError("Satış tutarı negatif olamaz.")
    sale_id = uuid.uuid4().hex[:12]
    with connect() as conn:
        conn.execute("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?)", (sale_id, channel, float(amount), currency.upper(), sale_date or _now()[:10], note, _now()))
    return sale_id


def sales_summary(currency: str = "TRY") -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS total FROM sales WHERE currency=?", (currency.upper(),)).fetchone()
    return {"count": int(row["n"]), "total": float(row["total"]), "currency": currency.upper()}


def create_proposal(action_type: str, payload: dict[str, Any], preview: str, ttl_minutes: int = 15) -> str:
    proposal_id = uuid.uuid4().hex[:10].upper()
    now = datetime.now(timezone.utc)
    with connect() as conn:
        conn.execute(
            "INSERT INTO pending_actions (id, action_type, payload_json, preview, status, created_at, expires_at) VALUES (?, ?, ?, ?, 'pending', ?, ?)",
            (proposal_id, action_type, json.dumps(payload, ensure_ascii=False), preview, now.isoformat(timespec="seconds"), (now + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")),
        )
    return proposal_id


def get_proposal(proposal_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM pending_actions WHERE id=?", (str(proposal_id).upper(),)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["payload"] = json.loads(result.pop("payload_json"))
    if result["status"] == "pending" and datetime.fromisoformat(result["expires_at"]) < datetime.now(timezone.utc):
        mark_proposal(proposal_id, "expired", "Teklifin süresi doldu.")
        result["status"] = "expired"
    return result


def claim_proposal(proposal_id: str) -> bool:
    """Atomically claim one unexpired pending action so side effects cannot run twice."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as conn:
        cur = conn.execute(
            "UPDATE pending_actions SET status='executing' WHERE id=? AND status='pending' AND expires_at>?",
            (str(proposal_id).upper(), now),
        )
    return cur.rowcount == 1


def mark_proposal(proposal_id: str, status: str, result: str = "") -> None:
    if status not in {"pending", "executing", "completed", "failed", "expired", "cancelled"}:
        raise ValueError("Geçersiz teklif durumu.")
    with connect() as conn:
        conn.execute("UPDATE pending_actions SET status=?, result=? WHERE id=?", (status, result, str(proposal_id).upper()))
