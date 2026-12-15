from datetime import datetime


def test_conversation_record_is_durable_and_enabled_by_default(monkeypatch, tmp_path):
    import memory.conversations as conv

    monkeypatch.setattr(conv, "DIR", tmp_path)
    monkeypatch.setattr(conv, "_cache", {"at": float("inf"), "value": {"enabled": True, "days": 3650}})
    conv.record("Emir: araştırmayı kaydet", "JARVIS: Kaydettim", datetime(2026, 12, 15, 12, 0))
    path = tmp_path / "2026-12-15.jsonl"
    assert path.is_file()
    assert "araştırmayı kaydet" in path.read_text(encoding="utf-8")
    assert conv.flush()


def test_conversation_memory_default_is_on_when_setting_is_missing(monkeypatch):
    import memory.config_manager as config

    monkeypatch.setattr(config, "load_api_keys", lambda: {})
    result = config.get_conversation_memory()
    assert result["enabled"] is True
    assert result["days"] == 3650
