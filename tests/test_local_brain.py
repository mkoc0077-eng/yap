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
