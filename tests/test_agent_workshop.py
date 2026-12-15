from __future__ import annotations

from actions import agent_workshop as workshop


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


def test_agent_workshop_exposes_required_mission_schema():
    assert workshop.TOOL["name"] == "agent_workshop"
    assert workshop.TOOL["parameters"]["required"] == ["mission"]
