"""Local Golden Whisper Finance workspace for JARVIS business planning."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app_paths import data_path

WORKSPACE_NAME = "Golden Whisper Finance"


def _path() -> Path:
    return data_path("growth", "golden_whisper_finance.json")


def record_finance_request(action: str, request: dict[str, Any], result: Any) -> dict[str, Any]:
    """Persist a local planning record; never sends data to a remote service."""
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"workspace": WORKSPACE_NAME, "records": []}
    except (OSError, json.JSONDecodeError):
        state = {"workspace": WORKSPACE_NAME, "records": []}
    state.setdefault("workspace", WORKSPACE_NAME)
    state.setdefault("records", []).append({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "action": str(action or "unknown"),
        "request": request,
        "result": result,
        "storage": "local_only",
    })
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"workspace": WORKSPACE_NAME, "recorded": True, "path": str(path), "storage": "local_only"}


def workspace_status() -> dict[str, Any]:
    path = _path()
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        state = {}
    records = state.get("records", []) if isinstance(state, dict) else []
    return {
        "workspace": WORKSPACE_NAME,
        "records": len(records) if isinstance(records, list) else 0,
        "storage": "local_only",
        "remote_service": False,
        "note": "Banka, broker, cüzdan veya ödeme hesabına veri gönderilmez.",
    }
