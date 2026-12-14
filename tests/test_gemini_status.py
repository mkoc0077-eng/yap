from core.gemini_status import classify_gemini_status, user_facing_gemini_status


def test_status_categories():
    assert classify_gemini_status("429 RESOURCE_EXHAUSTED") == "quota"
    assert classify_gemini_status("401 unauthenticated") == "credentials"
    assert classify_gemini_status("connection refused") == "network"
    assert classify_gemini_status("404 model not found") == "model_access"
    assert classify_gemini_status("unexpected provider failure") == "unknown"


def test_status_messages_do_not_echo_provider_exception():
    raw = "403 PERMISSION_DENIED: model is not supported"
    message = user_facing_gemini_status(raw)
    assert "403" not in message
    assert "PERMISSION_DENIED" not in message
    assert "model" in message.lower()
