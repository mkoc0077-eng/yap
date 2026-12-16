from __future__ import annotations

from core.local_brain import respond


def test_local_brain_answers_status_without_network_model():
    reply = respond("sistem durumu")
    assert reply.handled is True
    assert "API'siz yerel mod aktif" in reply.text


def test_local_brain_answers_help_in_turkish():
    reply = respond("yardım")
    assert reply.handled is True
    assert "temel" in reply.text.lower()
    assert "Gmail" in reply.text


def test_local_brain_makes_a_truthful_plan_without_claiming_external_success():
    reply = respond("şirket Gmail asistanı için plan yap")
    assert reply.handled is True
    assert "OAuth" in reply.text
    assert "test et" in reply.text


def test_local_brain_does_not_fake_general_ai_completion():
    reply = respond("müşteriler için kusursuz bir satış ajanı yaz")
    assert reply.handled is False
    assert "gerektiriyor" in reply.text
    assert "başardım" not in reply.text.lower()


def test_local_brain_safe_calculator():
    reply = respond("hesapla 12 * (3 + 2)")
    assert reply.handled is True
    assert reply.text == "Sonuç: 60"


def test_local_brain_persists_notes_and_searches_them(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_LOCAL_BRAIN_DIR", str(tmp_path))
    saved = respond("not al şirket asistanı için OAuth kontrolü")
    found = respond("not ara OAuth")
    assert "kaydettim" in saved.text
    assert "şirket asistanı" in found.text


def test_local_brain_persists_tasks_and_reminders(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_LOCAL_BRAIN_DIR", str(tmp_path))
    task = respond("görev ekle test raporunu hazırla")
    reminder = respond("hatırlatıcı yarın 09:15 toplantı")
    assert "görev listesine" in task.text
    assert "Hatırlatıcıyı" in reminder.text
    assert "toplantı" in respond("hatırlatıcılar").text


def test_local_brain_plans_youtube_content_without_claiming_upload(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("JARVIS_LOCAL_BRAIN_DIR", str(tmp_path))
    reply = respond("youtube plan Türkçe yapay zeka eğitimi")
    assert reply.handled is True
    assert "telif" in reply.text
    assert "YouTube'a yükleme yapmaz" in reply.text


def test_local_brain_saves_youtube_ideas_locally(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_LOCAL_BRAIN_DIR", str(tmp_path))
    saved = respond("youtube fikir ekle küçük işletmeler için bütçe ipuçları")
    listed = respond("youtube fikir listesi")
    assert "yerel olarak kaydedildi" in saved.text
    assert "bütçe ipuçları" in listed.text


def test_local_brain_estimates_creator_revenue_from_explicit_rpm_assumptions():
    reply = respond("youtube gelir hesapla 100000 20 50 TRY")
    assert reply.handled is True
    assert "2,000.00–5,000.00 TRY" in reply.text
    assert "garanti" in reply.text

    non_finite = respond("youtube gelir hesapla 100000 20 nan TRY")
    assert "sonlu" in non_finite.text

    fractional_views = respond("youtube gelir hesapla 100000.5 20 50 TRY")
    assert "tam sayı" in fractional_views.text
