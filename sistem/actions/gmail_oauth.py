"""Local desktop OAuth flow for adding Gmail mailboxes to JARVIS."""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import save_gmail_account

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"


def _get_account_email(access_token: str) -> str:
    req = Request(PROFILE_URL, headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"})
    try:
        with urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Gmail profil doğrulaması başarısız ({type(exc).__name__}).") from None
    email = str(payload.get("emailAddress", "") or "").strip().lower()
    if "@" not in email:
        raise RuntimeError("Google, yetkilendirilen Gmail adresini doğrulayamadı.")
    return email


def connect_gmail_account(*, client_id: str, client_secret: str) -> dict[str, str]:
    """Run Google's installed-app OAuth flow, verify mailbox, save refresh token locally."""
    client_id = str(client_id or "").strip()
    client_secret = str(client_secret or "").strip()
    if not client_id or not client_secret:
        raise ValueError("Google Cloud Desktop OAuth Client ID ve Client Secret gerekli.")
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError("Gmail OAuth bağımlılığı kurulu değil; Jarwis'i güncel bağımlılıklarla yeniden kur.") from exc

    client_config: dict[str, Any] = {"installed": {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": AUTH_URI,
        "token_uri": TOKEN_URI,
        "redirect_uris": ["http://localhost"],
    }}
    try:
        flow = InstalledAppFlow.from_client_config(
            client_config,
            scopes=GMAIL_SCOPES,
            autogenerate_code_verifier=True,
        )
        credentials = flow.run_local_server(
            host="localhost",
            bind_addr="127.0.0.1",
            port=0,
            open_browser=True,
            access_type="offline",
            prompt="consent select_account",
            timeout_seconds=300,
        )
    except Exception as exc:
        raise RuntimeError(f"Google OAuth tamamlanamadı ({type(exc).__name__}); bağlantıyı yeniden dene.") from None

    refresh_token = str(getattr(credentials, "refresh_token", "") or "").strip()
    access_token = str(getattr(credentials, "token", "") or "").strip()
    if not refresh_token or not access_token:
        raise RuntimeError("Google'dan refresh token alınamadı. Google hesabındaki JARVIS uygulama iznini kaldırıp tekrar bağla.")
    email = _get_account_email(access_token)
    saved_email = save_gmail_account(
        client_id=client_id,
        client_secret=client_secret,
        email=email,
        refresh_token=refresh_token,
    )
    return {"email": saved_email, "status": "connected"}
