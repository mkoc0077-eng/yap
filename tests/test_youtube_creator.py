from __future__ import annotations

import json

from plugins import youtube_creator as creator


def test_create_package_and_calendar_are_local_only(tmp_path, monkeypatch):
    file = tmp_path / "youtube_creator.json"
    monkeypatch.setenv("JARVIS_YOUTUBE_CREATOR_FILE", str(file))
    result = creator.run(
        {
            "action": "create_package",
            "title": "Türkçe model rehberi",
            "topic": "Yerel yapay zeka modelleri",
            "format": "Short",
            "hook": "API olmadan başlayın",
            "tags": "AI, teknoloji",
            "scheduled_for": "2026-12-20T18:00:00+03:00",
        }
    )
    assert "yerel" in result.lower()
    assert "yüklenmedi" in result.lower()
    package = json.loads(file.read_text(encoding="utf-8"))["packages"][0]
    assert package["status"] == "draft"
    assert package["tags"] == ["AI", "teknoloji"]
    listed = creator.run({"action": "calendar"})
    assert "Türkçe model rehberi" in listed
    assert "senkronize değildir" in listed


def test_create_package_requires_timezone_for_schedule(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_YOUTUBE_CREATOR_FILE", str(tmp_path / "state.json"))
    result = creator.run(
        {
            "action": "create_package",
            "title": "Test",
            "scheduled_for": "2026-12-20T18:00:00",
        }
    )
    assert "saat dilimi" in result
    assert not (tmp_path / "state.json").exists()


def test_user_reported_metrics_and_revenue_estimate(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_YOUTUBE_CREATOR_FILE", str(tmp_path / "state.json"))
    creator.run(
        {"action": "create_package", "title": "Analitik deneme", "topic": "test"}
    )
    result = creator.run(
        {
            "action": "record_metrics",
            "video_id": "1",
            "views": 1250,
            "watch_hours": 86.5,
            "subscribers_gained": 12,
            "affiliate_revenue": 20,
            "currency": "TRY",
        }
    )
    assert "YouTube Analytics'ten çekilmedi" in result
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["packages"][0]["metrics"][0]["views"] == 1250
    forecast = creator.run(
        {
            "action": "revenue_estimate",
            "estimated_views": 100000,
            "rpm_low": 20,
            "rpm_high": 50,
            "currency": "TRY",
        }
    )
    assert "2,000.00–5,000.00 TRY" in forecast
    assert "garantisi" in forecast


def test_published_status_is_reported_not_verified_and_checklist_is_truthful(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("JARVIS_YOUTUBE_CREATOR_FILE", str(tmp_path / "state.json"))
    creator.run({"action": "create_package", "title": "Deneme", "topic": "test"})
    result = creator.run(
        {"action": "set_status", "video_id": "1", "status": "published"}
    )
    assert "YouTube tarafından doğrulanmadı" in result
    checklist = creator.run({"action": "checklist"})
    assert "telif" in checklist.lower()
    assert "beyan" in checklist.lower()


def test_revenue_estimate_rejects_inverted_rpm_range():
    result = creator.run(
        {
            "action": "revenue_estimate",
            "estimated_views": 1000,
            "rpm_low": 20,
            "rpm_high": 10,
        }
    )
    assert "high" in result


def test_revenue_estimate_rejects_non_finite_rpm():
    result = creator.run(
        {
            "action": "revenue_estimate",
            "estimated_views": 1000,
            "rpm_low": 20,
            "rpm_high": "nan",
        }
    )
    assert "sonlu bir sayı" in result
