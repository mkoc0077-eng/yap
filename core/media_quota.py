"""Quota-aware checkpointing for long-running AI media projects.

Provider quotas cannot be removed by application code. This module prevents
lost work and duplicate paid calls: completed units are reused, quota errors
pause the project, and retry timing is persisted in the project manifest.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import re
import time
from typing import Any


QUOTA_MARKERS = (
    "quota",
    "rate limit",
    "429",
    "resource_exhausted",
    "daily limit",
    "too many requests",
    "insufficient credits",
)


@dataclass(frozen=True)
class MediaUnit:
    id: str
    kind: str
    status: str = "pending"
    attempts: int = 0
    output: str = ""
    error: str = ""
    provider: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_quota_error(error: object) -> bool:
    text = str(error or "").casefold()
    return any(marker in text for marker in QUOTA_MARKERS)


def ensure_units(project: dict, unit_ids: list[str], kind: str = "video") -> list[dict]:
    """Add missing units without resetting completed work."""
    current = project.setdefault("media_units", [])
    known = {str(unit.get("id")): unit for unit in current if isinstance(unit, dict)}
    for unit_id in unit_ids:
        if unit_id not in known:
            known[unit_id] = MediaUnit(id=unit_id, kind=kind, updated_at=_now()).to_dict()
    project["media_units"] = [known[unit_id] for unit_id in unit_ids]
    return project["media_units"]


def mark_started(project: dict, unit_id: str, provider: str = "") -> dict:
    unit = _unit(project, unit_id)
    if unit.get("status") == "done" and unit.get("output"):
        return unit
    unit.update(status="running", attempts=int(unit.get("attempts") or 0) + 1, provider=provider, error="", updated_at=_now())
    project["status"] = "producing"
    return unit


def mark_done(project: dict, unit_id: str, output: str, provider: str = "") -> dict:
    unit = _unit(project, unit_id)
    unit.update(status="done", output=str(output), provider=provider or unit.get("provider", ""), error="", updated_at=_now())
    _refresh(project)
    return unit


def mark_error(project: dict, unit_id: str, error: object, retry_after: float = 300.0) -> dict:
    unit = _unit(project, unit_id)
    message = str(error)[:1000]
    if is_quota_error(message):
        unit.update(status="waiting_quota", error=message, updated_at=_now())
        project["status"] = "waiting_quota"
        project["quota_retry_at"] = time.time() + max(30.0, float(retry_after))
    else:
        unit.update(status="failed", error=message, updated_at=_now())
        project["status"] = "production_failed"
    return unit


def resumable_units(project: dict) -> list[dict]:
    """Return only units that need work; completed outputs are never repeated."""
    return [unit for unit in project.get("media_units", []) if unit.get("status") in {"pending", "failed", "waiting_quota"}]


def can_retry(project: dict) -> bool:
    return time.time() >= float(project.get("quota_retry_at") or 0)


def _unit(project: dict, unit_id: str) -> dict:
    for unit in project.setdefault("media_units", []):
        if str(unit.get("id")) == str(unit_id):
            return unit
    raise KeyError(f"unknown media unit: {unit_id}")


def _refresh(project: dict) -> None:
    units = project.get("media_units") or []
    if units and all(unit.get("status") == "done" and unit.get("output") for unit in units):
        project["status"] = "media_ready"
        project.pop("quota_retry_at", None)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
