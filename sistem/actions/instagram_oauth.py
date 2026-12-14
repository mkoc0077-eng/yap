"""Desktop Instagram OAuth via a server-side broker; no Meta app credentials live here."""
from __future__ import annotations

import json
import re
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from typing import Any

from actions.business_integrations import load_integrations, save_integrations

BROKER_BASE_URL = "https://igbroker-jmo9cvl2.manus.space"
POLL_INTERVAL_SECONDS = 2.0
MAX_POLL_SECONDS = 600
REQUEST_TIMEOUT_SECONDS = 15
CALLBACK_PATH = "/api/instagram/oauth/callback"
REQUIRED_SCOPES = {"instagram_business_basic", "instagram_business_manage_insights"}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validated_base_url() -> str:
    raw = BROKER_BASE_URL.strip()
    if not raw:
        raise RuntimeError("Instagram bağlantı hizmeti henüz yapılandırılmadı.")
    try:
        parsed = urlsplit(raw)
        valid_port = parsed.port in (None, 443)
    except ValueError:
        valid_port = False
        parsed = urlsplit("")
    if (parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password
            or not valid_port or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise RuntimeError("Instagram bağlantı hizmeti HTTPS olarak yapılandırılmalı.")
    return f"https://{parsed.netloc}"


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with build_opener(_NoRedirect).open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            # Do not accept redirects, even if a custom opener ever follows one.
            final = urlsplit(response.geturl())
            target = urlsplit(url)
            if final.scheme != "https" or final.netloc.lower() != target.netloc.lower():
                raise RuntimeError("Instagram bağlantı hizmeti güvenli yanıt vermedi.")
            body = response.read(65_537)
            if len(body) > 65_536:
                raise RuntimeError("Instagram bağlantı hizmetinden geçersiz yanıt alındı.")
            result = json.loads(body.decode("utf-8"))
    except HTTPError:
        raise RuntimeError("Instagram bağlantı hizmeti isteği reddetti.") from None
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        raise RuntimeError("Instagram bağlantı hizmetine güvenli bağlantı kurulamadı.") from None
    if not isinstance(result, dict):
        raise RuntimeError("Instagram bağlantı hizmetinden geçersiz yanıt alındı.")
    return result


def _authorization_url(value: Any, *, expected_redirect_uri: str) -> str:
    url = str(value or "")
    try:
        parsed = urlsplit(url)
        valid_port = parsed.port in (None, 443)
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        parsed = urlsplit("")
        valid_port = False
        query = {}
    if (parsed.scheme.lower() != "https" or parsed.hostname != "www.instagram.com"
            or parsed.path != "/oauth/authorize" or parsed.username or parsed.password
            or parsed.fragment or not valid_port):
        raise RuntimeError("Instagram yetkilendirme bağlantısı güvenli biçimde doğrulanamadı.")
    expected_fields = {"client_id", "redirect_uri", "response_type", "scope", "state", "enable_fb_login"}
    if set(query) != expected_fields or any(len(values) != 1 for values in query.values()):
        raise RuntimeError("Instagram yetkilendirme izinleri doğrulanamadı.")
    scopes = {part for part in query["scope"][0].replace(",", " ").split() if part}
    if (not re.fullmatch(r"\d{5,30}", query["client_id"][0])
            or query["redirect_uri"][0] != expected_redirect_uri
            or query["response_type"][0] != "code"
            or scopes != REQUIRED_SCOPES
            or query["enable_fb_login"][0] != "false"
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", query["state"][0])):
        raise RuntimeError("Instagram yetkilendirme izinleri doğrulanamadı.")
    return url


def _parse_expiry(data: dict[str, Any]) -> str:
    expiry = data.get("expires_at")
    if isinstance(expiry, (int, float)) and expiry > 0:
        return datetime.fromtimestamp(float(expiry), timezone.utc).isoformat()
    if isinstance(expiry, str) and expiry.strip():
        try:
            parsed = datetime.fromisoformat(expiry.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc).isoformat()
        except ValueError:
            raise RuntimeError("Instagram bağlantısının süre bilgisi geçersiz.") from None
    try:
        seconds = int(data.get("expires_in", 0))
    except (TypeError, ValueError):
        seconds = 0
    if seconds <= 0 or seconds > 365 * 24 * 60 * 60:
        raise RuntimeError("Instagram bağlantısının süre bilgisi geçersiz.")
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def _save_instagram_account(data: dict[str, Any]) -> dict[str, str]:
    token = str(data.get("access_token", "") or "").strip()
    user_id = str(data.get("user_id", "") or "").strip()
    username = str(data.get("username", "") or "").strip()
    account_type = str(data.get("account_type", "") or "").strip()
    scopes = data.get("scopes")
    normalized_type = account_type.casefold().replace("-", "_")
    if (not token or len(token) > 8192 or any(ch.isspace() for ch in token)
            or not user_id.isdecimal() or len(user_id) > 64 or not username
            or normalized_type not in {"business", "media_creator", "creator"}
            or len(username) > 100 or not isinstance(scopes, list)
            or len(scopes) != len(REQUIRED_SCOPES) or set(map(str, scopes)) != REQUIRED_SCOPES):
        raise RuntimeError("Instagram bağlantı yanıtındaki hesap bilgileri eksikti.")
    expires_at = _parse_expiry(data)
    config = load_integrations()
    provider = config.setdefault("instagram", {})
    if not isinstance(provider, dict):
        provider = config["instagram"] = {}
    api_version = provider.get("api_version", "v26.0")
    provider.update({
        "access_token": token,
        "user_id": user_id,
        "username": username,
        "account_type": account_type,
        "expires_at": expires_at,
        "token_obtained_at": datetime.now(timezone.utc).isoformat(),
        "token_source": "instagram_login",
        "api_version": api_version,
    })
    save_integrations(config)
    return {"username": username, "account_type": account_type}


def connect_instagram_account(*, open_browser=None,
                              poll_interval: float = POLL_INTERVAL_SECONDS,
                              max_poll_seconds: int = MAX_POLL_SECONDS) -> dict[str, str]:
    """Start broker handoff, open only validated Instagram auth URL, and poll to completion."""
    base = _validated_base_url()
    started = _post_json(base + "/api/instagram/oauth/start", {})
    auth_url = _authorization_url(started.get("authorization_url"),
                                  expected_redirect_uri=base + CALLBACK_PATH)
    handoff_id = str(started.get("handoff_id", "") or "").strip()
    poll_secret = str(started.get("poll_secret", "") or "").strip()
    try:
        expires_in = int(started.get("expires_in", 0))
    except (TypeError, ValueError):
        expires_in = 0
    if (not re.fullmatch(r"[A-Za-z0-9_-]{43}", handoff_id)
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", poll_secret)
            or not 0 < expires_in <= MAX_POLL_SECONDS):
        raise RuntimeError("Instagram bağlantı hizmeti geçersiz el sıkışma bilgisi döndürdü.")
    # Browser launch and all network activity run on the caller's background worker thread.
    try:
        open_browser = open_browser or webbrowser.open_new_tab
        opened = open_browser(auth_url)
    except Exception:
        raise RuntimeError("Instagram yetkilendirme sayfası açılamadı.") from None
    if opened is False:
        raise RuntimeError("Instagram yetkilendirme sayfası açılamadı.")

    timeout = min(max(1, int(max_poll_seconds)), expires_in, MAX_POLL_SECONDS)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = _post_json(base + "/api/instagram/oauth/poll", {
            "handoff_id": handoff_id, "poll_secret": poll_secret})
        status = str(result.get("status", "") or "").lower()
        if status == "completed":
            account = result.get("account") if isinstance(result.get("account"), dict) else result
            return _save_instagram_account(account)
        if status == "error":
            raise RuntimeError("Instagram yetkilendirmesi tamamlanamadı. Lütfen yeniden dene.")
        if status != "pending":
            raise RuntimeError("Instagram bağlantı hizmetinden geçersiz durum alındı.")
        time.sleep(min(max(0.1, poll_interval), max(0, deadline - time.monotonic())))
    raise RuntimeError("Instagram yetkilendirme zaman aşımına uğradı. Lütfen yeniden dene.")
