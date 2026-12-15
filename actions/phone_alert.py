"""Configured emergency phone-call alert for Emir.

The action never accepts a destination number from the model. It uses one
operator-configured number and a Twilio-compatible provider, with a strict
severity and rate gate. Without credentials it reports setup status instead
of pretending that a call happened.
"""

from __future__ import annotations

import os
import time
from threading import Lock
from xml.sax.saxutils import escape

import requests

_LOCK = Lock()
_LAST_CALL = 0.0
_MIN_INTERVAL = 300.0


def _cfg() -> dict[str, str]:
    return {
        "sid": os.getenv("JARVIS_TWILIO_ACCOUNT_SID", "").strip(),
        "token": os.getenv("JARVIS_TWILIO_AUTH_TOKEN", "").strip(),
        "from": os.getenv("JARVIS_TWILIO_FROM", "").strip(),
        "to": os.getenv("JARVIS_EMIR_PHONE", "").strip(),
    }


def phone_alert(parameters: dict, player=None, **_kwargs) -> str:
    global _LAST_CALL
    p = dict(parameters or {})
    severity = str(p.get("severity") or "").strip().lower()
    message = " ".join(str(p.get("message") or "").split())
    if severity not in {"critical", "emergency"}:
        return "Telefon araması yalnızca critical veya emergency önem seviyesinde açılır."
    if not message:
        return "Telefon araması için kısa bir önemli durum mesajı gerekiyor."

    cfg = _cfg()
    missing = [key for key, value in cfg.items() if not value]
    if missing:
        return (
            "Telefon araması hazır değil: yapılandırılmamış alanlar: "
            + ", ".join(missing)
            + ". Telegram ve telefon dashboard bildirimleri yine kullanılabilir."
        )

    with _LOCK:
        remaining = _MIN_INTERVAL - (time.time() - _LAST_CALL)
        if remaining > 0:
            return f"Telefon araması rate-limit nedeniyle ertelendi; yaklaşık {int(remaining)} saniye beklenmeli."
        _LAST_CALL = time.time()

    twiml = (
        "<Response><Say language=\"tr-TR\" voice=\"alice\">"
        + escape(f"JARVIS önemli uyarı: {message}")
        + "</Say></Response>"
    )
    url = f"https://api.twilio.com/2010-04-01/Accounts/{cfg['sid']}/Calls.json"
    try:
        response = requests.post(
            url,
            auth=(cfg["sid"], cfg["token"]),
            data={"From": cfg["from"], "To": cfg["to"], "Twiml": twiml},
            timeout=20,
        )
        if response.status_code >= 300:
            return f"Telefon araması başlatılamadı: sağlayıcı HTTP {response.status_code} döndürdü."
        data = response.json()
        call_sid = str(data.get("sid") or "")
        if not call_sid:
            return "Telefon araması başlatılamadı: sağlayıcı doğrulanabilir çağrı kimliği döndürmedi."
        return f"Telefon araması sağlayıcı tarafından başlatıldı; çağrı kimliği: {call_sid}."
    except requests.RequestException as exc:
        return f"Telefon araması başlatılamadı; ağ/sağlayıcı sorunu: {type(exc).__name__}."


TOOL = {
    "name": "phone_alert",
    "description": (
        "Call Emir's configured phone number for a verified critical or emergency JARVIS event. "
        "Use only for genuinely important incidents after safe local handling. The destination "
        "is fixed in local configuration; never pass or invent a phone number. Without Twilio "
        "credentials this tool reports setup status and does not claim a call happened."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "severity": {"type": "STRING", "enum": ["critical", "emergency"]},
            "message": {"type": "STRING", "description": "Short Turkish message to speak on the call."},
        },
        "required": ["severity", "message"],
    },
    "handler": phone_alert,
}
