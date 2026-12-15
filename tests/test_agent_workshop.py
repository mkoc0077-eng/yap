from __future__ import annotations

from pathlib import Path

from actions import agent_workshop as workshop
from actions import dev_agent


def test_agent_workshop_requires_a_mission():
    assert "hedefini" in workshop.agent_workshop({})


def test_agent_workshop_delegates_real_build_with_bounded_timeout(monkeypatch):
    seen = {}

    def fake_dev_agent(parameters, **kwargs):
        seen.update(parameters)
        return "verified build result"

    monkeypatch.setattr(workshop, "dev_agent", fake_dev_agent)
    result = workshop.agent_workshop(
        {
            "mission": "Türkçe görevleri planlayan araştırma ajanı",
            "agent_name": "research_agent",
            "language": "python",
            "timeout": 9999,
        }
    )

    assert result == "verified build result"
    assert seen["project_name"] == "research_agent"
    assert seen["language"] == "python"
    assert seen["timeout"] == 300
    assert "Türkçe görevleri planlayan araştırma ajanı" in seen["description"]
    assert "bounded repair" in seen["description"]


def test_agent_workshop_retries_in_fresh_folder_when_destination_is_full(monkeypatch):
    calls = []

    def fake_dev_agent(parameters, **kwargs):
        calls.append(dict(parameters))
        if len(calls) == 1:
            return "Project folder is not empty: /tmp/company-assistant"
        return "fresh project verified"

    monkeypatch.setattr(workshop, "dev_agent", fake_dev_agent)
    result = workshop.agent_workshop(
        {
            "mission": "Gmail şirket asistanı",
            "agent_name": "company_assistant",
            "project_path": "/tmp/company-assistant",
        }
    )

    assert "yeni güvenli klasörde yeniden denendi" in result
    assert calls[1]["project_path"] == ""
    assert calls[1]["project_name"] == "company_assistant-jarvis"


def test_agent_workshop_exposes_required_mission_schema():
    assert workshop.TOOL["name"] == "agent_workshop"
    assert workshop.TOOL["parameters"]["required"] == ["mission"]


def test_quality_checks_pass_for_compilable_python(tmp_path: Path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    report = dev_agent._quality_checks("python", tmp_path)
    assert "QUALITY_OK [compileall]" in report


def test_quality_checks_detect_syntax_failure(tmp_path: Path):
    (tmp_path / "main.py").write_text("def broken(:\n", encoding="utf-8")
    report = dev_agent._quality_checks("python", tmp_path)
    assert "QUALITY_FAILURE [compileall]" in report
