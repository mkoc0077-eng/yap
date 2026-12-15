from __future__ import annotations

from pathlib import Path

from actions import phone_alert


ROOT = Path(__file__).resolve().parents[1]


def test_phone_alert_never_accepts_noncritical_progress_calls(monkeypatch):
    result = phone_alert.phone_alert({"severity": "info", "message": "normal ilerleme"})
    assert "yalnızca critical" in result


def test_phone_alert_reports_missing_provider_without_claiming_success(monkeypatch):
    for key in (
        "JARVIS_TWILIO_ACCOUNT_SID",
        "JARVIS_TWILIO_AUTH_TOKEN",
        "JARVIS_TWILIO_FROM",
        "JARVIS_EMIR_PHONE",
    ):
        monkeypatch.delenv(key, raising=False)
    result = phone_alert.phone_alert({"severity": "critical", "message": "Acil durum"})
    assert "hazır değil" in result
    assert "başlatıldı" not in result


def test_dashboard_has_installable_mobile_shell():
    html = (ROOT / "dashboard/static/app.html").read_text(encoding="utf-8")
    manifest = (ROOT / "dashboard/static/manifest.webmanifest").read_text(encoding="utf-8")
    worker = (ROOT / "dashboard/static/sw.js").read_text(encoding="utf-8")
    assert "/manifest.webmanifest" in html
    assert "beforeinstallprompt" in html
    assert "/api/history?limit=50" in html
    assert "serviceWorker.register('/sw.js')" in html
    assert '"display": "standalone"' in manifest
    assert '"/icons/icon-192.png"' in manifest
    assert (ROOT / "dashboard/static/icons/icon-192.png").is_file()
    assert (ROOT / "dashboard/static/icons/icon-512.png").is_file()
    assert "addEventListener('fetch'" in worker


def test_dashboard_remote_approval_requires_authenticated_https_flow():
    html = (ROOT / "dashboard/static/app.html").read_text(encoding="utf-8")
    server = (ROOT / "dashboard/server.py").read_text(encoding="utf-8")
    confirm = (ROOT / "core/confirm.py").read_text(encoding="utf-8")
    assert "/api/confirmation" in html
    assert "/api/confirmation/resolve" in html
    assert "HTTPS is required for remote approval" in server
    assert "pending_snapshot" in confirm
