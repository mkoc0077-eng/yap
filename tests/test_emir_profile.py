from __future__ import annotations

from core.emir_profile import load_emir_profile_instructions
from core.gemini_status import classify_gemini_status, user_facing_gemini_status


def test_emir_profile_requires_real_tool_results_and_turkish_behavior():
    text = load_emir_profile_instructions()
    assert "The user is Emir" in text
    assert "Never report" in text
    assert "Speak Turkish" in text
    assert "Do not bypass" in text


def test_gemini_quota_is_not_exposed_as_raw_api_error():
    raw = "429 RESOURCE_EXHAUSTED: quota exceeded"
    assert classify_gemini_status(raw) == "quota"
    message = user_facing_gemini_status(raw)
    assert "429" not in message
    assert "RESOURCE_EXHAUSTED" not in message
    assert "yazılı sohbeti açık tutuyor" in message


def test_gemini_invalid_key_has_actionable_status_without_raw_error():
    raw = "API key not valid. Please pass a valid API key."
    assert classify_gemini_status(raw) == "credentials"
    message = user_facing_gemini_status(raw)
    assert "API anahtarını" in message
    assert "API key not valid" not in message
