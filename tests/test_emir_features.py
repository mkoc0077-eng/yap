from pathlib import Path


def test_halal_income_blocks_obvious_prohibited_categories():
    from plugins.halal_income import screen_idea

    result = screen_idea("casino betting sitesi")
    assert "Uygun değil" in result
    assert "casino" in result


def test_halal_income_allows_only_as_preliminary_screen():
    from plugins.halal_income import screen_idea

    result = screen_idea("etik tasarım hizmeti")
    assert "ön filtreyi geçti" in result
    assert "kesin hüküm" in result


def test_unity_creator_verifies_local_scaffold(tmp_path):
    from plugins.unity_creator import run

    result = run({"project_path": str(tmp_path / "demo"), "project_name": "Demo"})
    assert "doğrulandı" in result
    assert (tmp_path / "demo" / "README_JARVIS.md").is_file()
    assert (tmp_path / "demo" / "Assets" / "Scenes" / "Main.unity").is_file()
    assert "build alınmadı" in result


def test_business_growth_persists_goal_and_task(tmp_path, monkeypatch):
    import plugins.business_growth as growth

    monkeypatch.setattr(growth, "STATE_FILE", tmp_path / "growth.json")
    assert "kaydedildi" in growth.run({"action": "add_goal", "text": "İlk müşteri"})
    assert "kaydedildi" in growth.run({"action": "add_task", "text": "Teklif hazırla"})
    listing = growth.run({"action": "list"})
    assert "İlk müşteri" in listing
    assert "Teklif hazırla" in listing
