"""Local YouTube Creator workspace for JARVIS.

This tool drafts and tracks creator work on this device. It does not connect to,
read from, or publish to YouTube. Publishing and analytics values are explicitly
user-reported until an official OAuth integration is configured separately.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path

_LOCK = threading.RLock()
_MAX_PACKAGES = 300
_STATUSES = {"idea", "draft", "ready", "scheduled", "published"}

PLUGIN = {
    "name": "youtube_creator",
    "description": (
        "Plans and tracks a YouTube creator workflow locally, without a Gemini key or YouTube API: "
        "create_package stores a video brief and assistant-prepared title, hook, script, description, tags, "
        "thumbnail concept, CTA and optional timezone-aware schedule; calendar lists work; set_status "
        "updates a local status only; record_metrics stores user-supplied views, watch hours, subscribers, "
        "affiliate and sponsorship results; revenue_estimate calculates a range from user-supplied views "
        "and RPM; checklist returns pre-publication checks. Never claim that a video was uploaded, scheduled "
        "on YouTube, or that earnings are guaranteed. Review content, rights, disclosures and the final "
        "YouTube Studio action yourself."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create_package | calendar | set_status | record_metrics | revenue_estimate | checklist",
            },
            "video_id": {
                "type": "STRING",
                "description": "Local package ID or its 1-based calendar number.",
            },
            "title": {"type": "STRING", "description": "Video title or working title."},
            "topic": {
                "type": "STRING",
                "description": "Audience, problem and video topic.",
            },
            "format": {
                "type": "STRING",
                "description": "Long-form, Short, livestream, or another format.",
            },
            "hook": {"type": "STRING", "description": "Opening hook."},
            "script": {"type": "STRING", "description": "Draft script or outline."},
            "description": {
                "type": "STRING",
                "description": "Draft YouTube description.",
            },
            "tags": {
                "type": "STRING",
                "description": "Comma-separated tags or keywords.",
            },
            "thumbnail_concept": {
                "type": "STRING",
                "description": "Original thumbnail concept; not an image upload.",
            },
            "call_to_action": {
                "type": "STRING",
                "description": "Viewer CTA, affiliate or offer disclosure included when applicable.",
            },
            "scheduled_for": {
                "type": "STRING",
                "description": "Optional ISO-8601 date/time with a timezone offset, e.g. 2026-12-20T18:00:00+03:00.",
            },
            "status": {
                "type": "STRING",
                "description": "idea | draft | ready | scheduled | published. Status is local/user-reported, not verified with YouTube.",
            },
            "views": {"type": "INTEGER", "description": "User-supplied view count."},
            "watch_hours": {
                "type": "NUMBER",
                "description": "User-supplied watch hours.",
            },
            "subscribers_gained": {
                "type": "INTEGER",
                "description": "User-supplied subscriber count gained.",
            },
            "affiliate_revenue": {
                "type": "NUMBER",
                "description": "User-supplied affiliate revenue.",
            },
            "sponsorship_revenue": {
                "type": "NUMBER",
                "description": "User-supplied sponsorship revenue.",
            },
            "estimated_views": {
                "type": "INTEGER",
                "description": "Views used for a scenario estimate.",
            },
            "rpm_low": {
                "type": "NUMBER",
                "description": "User's low assumed revenue per 1,000 views, in the selected currency.",
            },
            "rpm_high": {
                "type": "NUMBER",
                "description": "User's high assumed revenue per 1,000 views, in the selected currency.",
            },
            "currency": {
                "type": "STRING",
                "description": "Currency code for user-entered financial assumptions, e.g. TRY or USD.",
            },
        },
        "required": ["action"],
    },
}


def _state_path() -> Path:
    override = os.environ.get("JARVIS_YOUTUBE_CREATOR_FILE")
    if override:
        return Path(override).expanduser()
    try:
        from core.paths import memory_dir

        return memory_dir() / "youtube_creator.json"
    except Exception:
        return Path.home() / ".jarvis" / "memory" / "youtube_creator.json"


def _load() -> dict:
    try:
        value = json.loads(_state_path().read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("packages"), list):
            return value
    except (OSError, json.JSONDecodeError):
        pass
    return {"packages": []}


def _save(state: dict) -> bool:
    path = _state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(
            prefix="youtube_creator_", suffix=".tmp", dir=path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(name, path)
        finally:
            try:
                os.unlink(name)
            except FileNotFoundError:
                pass
        return True
    except OSError:
        return False


def _text(parameters: dict, key: str, limit: int = 6000) -> str:
    return str(parameters.get(key) or "").strip()[:limit]


def _package_index(packages: list[dict], raw: str) -> int | None:
    if not raw:
        return None
    for index, item in enumerate(packages):
        if str(item.get("id")) == raw:
            return index
    try:
        index = int(raw) - 1
    except ValueError:
        return None
    return index if 0 <= index < len(packages) else None


def _calendar(packages: list[dict]) -> str:
    if not packages:
        return "YouTube içerik takvimi boş. Video fikri veya içerik paketi oluşturarak başlayabilirsin."
    rows = sorted(
        packages,
        key=lambda item: (
            item.get("scheduled_for") or "9999",
            item.get("created_at") or "",
        ),
    )
    lines = []
    for i, item in enumerate(rows[-50:], 1):
        when = item.get("scheduled_for") or "Tarih belirlenmedi"
        lines.append(
            f"{i}. [{item.get('status', 'draft')}] {item.get('title') or item.get('topic') or 'Başlıksız'} — {when} (yerel kayıt)"
        )
    return (
        "Yerel YouTube içerik takvimi (YouTube Studio ile senkronize değildir):\n"
        + "\n".join(lines)
    )


def _nonnegative(parameters: dict, name: str, *, integer: bool = False, default=None):
    value = parameters.get(name, default)
    if value is None or value == "":
        return None
    if integer:
        number = int(value)
        if number < 0:
            raise ValueError(f"{name} negatif olamaz")
        return number
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} sonlu bir sayı olmalı")
    if number < 0:
        raise ValueError(f"{name} negatif olamaz")
    return number


def run(parameters: dict, player=None, session_memory=None) -> str:
    parameters = parameters if isinstance(parameters, dict) else {}
    action = str(parameters.get("action") or "calendar").strip().casefold()
    if action == "revenue_estimate":
        try:
            views = _nonnegative(parameters, "estimated_views", integer=True)
            low = _nonnegative(parameters, "rpm_low")
            high = _nonnegative(parameters, "rpm_high")
            if views is None or low is None or high is None or high < low:
                return "Tahmin için estimated_views, rpm_low ve rpm_high değerlerini gir; RPM varsayımları negatif olmasın ve high, low'dan küçük olmasın."
            currency = (
                _text(parameters, "currency", 12).upper() or "para birimi belirtilmedi"
            )
            low_result = views / 1000 * low
            high_result = views / 1000 * high
            return (
                f"Varsayıma dayalı tahmin: {views:,} görüntülenme ve {low:g}–{high:g} {currency} RPM ile "
                f"yaklaşık {low_result:,.2f}–{high_result:,.2f} {currency}. Bu bir gelir garantisi veya YouTube Analytics verisi değildir; "
                "gerçek sonuç izleyici ülkesi, içerik, reklam uygunluğu ve platform koşullarına göre değişir."
            )
        except (TypeError, ValueError, OverflowError) as exc:
            return f"Gelir tahmini için geçersiz sayı: {exc}."

    if action == "checklist":
        return (
            "Yayın öncesi kontrol listesi — 1) Senaryo ve görseller özgün mü; müzik/görüntü hakları ve telif izinleri var mı? "
            "2) Başlık ve küçük resim yanıltıcı olmayan biçimde içeriği temsil ediyor mu? "
            "3) Sponsorluk/affiliate ve sentetik içerik beyanı gerekiyorsa eklendi mi? "
            "4) Çocuklara yönelik içerik ayarı doğru mu? 5) Altyazı, açıklama, bağlantılar ve CTA incelendi mi? "
            "6) Topluluk kuralları ve reklam uygunluğu kontrol edildi mi? 7) Dosya, görünürlük ve yayın saati YouTube Studio'da son kez doğrulandı mı? "
            "Bu kontrol listesi hukuki/politika onayı değildir."
        )

    with _LOCK:
        state = _load()
        packages = state["packages"]
        if action == "create_package":
            title = _text(parameters, "title", 180)
            topic = _text(parameters, "topic", 500)
            if not title and not topic:
                return "Bir video başlığı veya konusu gerekli; ondan sonra içerik paketi oluşturabilirim."
            schedule = _text(parameters, "scheduled_for", 64)
            if schedule:
                try:
                    parsed = datetime.fromisoformat(schedule.replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        return "scheduled_for için saat dilimi içeren ISO-8601 değer gir (ör. 2026-12-20T18:00:00+03:00); aksi hâlde yerel saat belirsiz kalır."
                except ValueError:
                    return "scheduled_for geçerli bir ISO-8601 tarih/saat olmalı."
            tags = _text(parameters, "tags", 1000)
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            item = {
                "id": uuid.uuid4().hex[:12],
                "created_at": now,
                "updated_at": now,
                "title": title,
                "topic": topic,
                "format": _text(parameters, "format", 40) or "long-form",
                "hook": _text(parameters, "hook", 1500),
                "script": _text(parameters, "script", 30000),
                "description": _text(parameters, "description", 5000),
                "tags": [
                    part.strip().lstrip("#") for part in tags.split(",") if part.strip()
                ][:30],
                "thumbnail_concept": _text(parameters, "thumbnail_concept", 1000),
                "call_to_action": _text(parameters, "call_to_action", 1000),
                "scheduled_for": schedule,
                "status": "draft",
                "metrics": [],
            }
            packages.append(item)
            del packages[:-_MAX_PACKAGES]
            if not _save(state):
                return "İçerik paketi hazırlandı fakat yerel dosyaya kaydedilemedi."
            return (
                f"Yerel YouTube içerik paketi kaydedildi (ID {item['id']}): {title or topic}. "
                "Taslak; YouTube'a yüklenmedi ve yayın zamanı YouTube Studio'ya gönderilmedi. "
                "Başlık, özgünlük, telif, beyanlar ve zamanlamayı yayımlamadan önce gözden geçir."
            )
        if action == "calendar":
            return _calendar(packages)
        if action == "set_status":
            index = _package_index(packages, _text(parameters, "video_id", 80))
            status = _text(parameters, "status", 20).casefold()
            if index is None:
                return "Yerel package ID'si veya takvimdeki 1 tabanlı numarayı belirt."
            if status not in _STATUSES:
                return "status şunlardan biri olmalı: idea, draft, ready, scheduled, published."
            packages[index]["status"] = status
            packages[index]["updated_at"] = (
                datetime.now().astimezone().isoformat(timespec="seconds")
            )
            if not _save(state):
                return "Durum değişikliği bu oturumda hazırlandı ancak kaydedilemedi."
            note = (
                " (senin bildirdiğin durum; YouTube tarafından doğrulanmadı)"
                if status == "published"
                else " (yalnızca yerel durum; YouTube'da yayın planlamaz)"
            )
            return f"{packages[index].get('title') or 'Video'} yerel durumu: {status}{note}."
        if action == "record_metrics":
            index = _package_index(packages, _text(parameters, "video_id", 80))
            if index is None:
                return "Analitikleri iliştirmek için yerel package ID'si veya takvim numarası gerekli."
            try:
                metric = {
                    "recorded_at": datetime.now()
                    .astimezone()
                    .isoformat(timespec="seconds"),
                    "views": _nonnegative(parameters, "views", integer=True),
                    "watch_hours": _nonnegative(parameters, "watch_hours"),
                    "subscribers_gained": _nonnegative(
                        parameters, "subscribers_gained", integer=True
                    ),
                    "affiliate_revenue": _nonnegative(parameters, "affiliate_revenue"),
                    "sponsorship_revenue": _nonnegative(
                        parameters, "sponsorship_revenue"
                    ),
                    "currency": _text(parameters, "currency", 12).upper(),
                    "source": "user-entered; not synced with YouTube",
                }
            except (TypeError, ValueError, OverflowError) as exc:
                return f"Analitik değeri geçersiz: {exc}."
            if not any(
                value is not None
                for key, value in metric.items()
                if key not in {"recorded_at", "currency", "source"}
            ):
                return "En az bir metrik gir: views, watch_hours, subscribers_gained, affiliate_revenue veya sponsorship_revenue."
            packages[index]["metrics"].append(metric)
            packages[index]["updated_at"] = metric["recorded_at"]
            if not _save(state):
                return "Metrikler hazırlandı fakat yerel dosyaya kaydedilemedi."
            return f"Kullanıcının girdiği metrikler {packages[index].get('title') or 'video'} kaydına eklendi; YouTube Analytics'ten çekilmedi."
    return "Geçersiz işlem. create_package, calendar, set_status, record_metrics, revenue_estimate veya checklist kullan."
