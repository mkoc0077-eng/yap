"""Read-only Instagram/TikTok account analytics using user-authorized official APIs."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import get_provider, config_path, load_integrations, save_integrations


def _json_request(request: Request, *, redact_api_error: bool = False) -> dict[str, Any]:
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Platform API HTTP {exc.code}; hesabın izinlerini ve token'ı kontrol et.") from None
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Platform API bağlantısı başarısız ({type(exc).__name__}).") from None
    if not isinstance(payload, dict):
        raise RuntimeError("Platform API beklenmeyen yanıt döndürdü.")
    err = payload.get("error")
    if err:
        if isinstance(err, dict) and str(err.get("code", "")).lower() in {"", "ok", "success"}:
            return payload
        message = ("Instagram API isteği reddedildi." if redact_api_error else
                   str(err.get("message", "API isteği reddedildi.")) if isinstance(err, dict) else "API isteği reddedildi.")
        raise RuntimeError(message[:250])
    return payload


def _parse_timestamp(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(float(value), timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
        except ValueError:
            return None
    return None


def _instagram_token(cfg: dict[str, Any]) -> str:
    token = str(cfg.get("access_token", "") or "").strip()
    if not token or cfg.get("token_source") != "instagram_login":
        return token
    expiry = _parse_timestamp(cfg.get("expires_at"))
    obtained = _parse_timestamp(cfg.get("token_obtained_at"))
    now = datetime.now(timezone.utc)
    if not expiry or not obtained or expiry <= now or expiry > now + timedelta(days=7) or obtained > now - timedelta(hours=24):
        return token
    # The official refresh endpoint requires the token in the URL; never log or surface this request URL.
    url = "https://graph.instagram.com/refresh_access_token?" + urlencode({
        "grant_type": "ig_refresh_token", "access_token": token})
    try:
        refreshed = _json_request(Request(url, headers={"Accept": "application/json"}), redact_api_error=True)
        new_token = str(refreshed.get("access_token", "") or "").strip()
        seconds = int(refreshed.get("expires_in", 0) or 0)
        if not new_token or seconds <= 0:
            return token
        full = load_integrations()
        provider = full.setdefault("instagram", {})
        provider.update({
            "access_token": new_token,
            "expires_at": (now + timedelta(seconds=seconds)).isoformat(),
            "token_obtained_at": now.isoformat(),
            "token_source": "instagram_login",
        })
        save_integrations(full)
        return new_token
    except (RuntimeError, TypeError, ValueError, OSError):
        # Keep the existing token and let the requested read-only API call return its own safe result.
        return token


def instagram_report() -> dict[str, Any]:
    cfg = get_provider("instagram")
    token = _instagram_token(cfg)
    user_id = str(cfg.get("user_id", "") or "").strip()
    version = str(cfg.get("api_version", "v26.0") or "v26.0")
    if not token or not user_id:
        return {"error": f"Instagram bağlantısı yok. Profesyonel hesabın user_id/token'ını yerel yapılandırmaya ekle: {config_path()}"}
    if not re.fullmatch(r"v\d+\.0", version):
        return {"error": "Instagram Graph API sürümü vN.0 biçiminde olmalı."}
    # Only basic, documented account insights are queried; availability varies by account and API version.
    query = urlencode({"metric": "reach,profile_views", "period": "day"})
    request = Request(f"https://graph.instagram.com/v26.0/{user_id}/insights?{query}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        result = _json_request(request, redact_api_error=True)
        return {"platform": "Instagram", "data": result.get("data", []), "note": "Yalnızca Meta'nın bu hesap/scope için döndürdüğü metrikler gösterilir."}
    except RuntimeError as exc:
        return {"error": f"Instagram Insights alınamadı: {exc}"}


def tiktok_report(video_limit: int = 10) -> dict[str, Any]:
    cfg = get_provider("tiktok")
    token = str(cfg.get("access_token", "") or "").strip()
    if not token:
        return {"error": f"TikTok Display API OAuth bağlantısı yok. Yerel yapılandırma: {config_path()}"}
    fields = "open_id,display_name,follower_count,following_count,likes_count,video_count"
    url = "https://open.tiktokapis.com/v2/user/info/?" + urlencode({"fields": fields})
    request = Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        user_response = _json_request(request)
        user = user_response.get("data", {}).get("user", {})
        limit = max(1, min(int(video_limit), 20))
        video_fields = "id,title,create_time,view_count,like_count,comment_count,share_count"
        video_url = "https://open.tiktokapis.com/v2/video/list/?" + urlencode({"fields": video_fields})
        video_request = Request(video_url, data=json.dumps({"max_count": limit}).encode("utf-8"), method="POST",
                                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"})
        video_response = _json_request(video_request)
        videos = video_response.get("data", {}).get("videos", [])
        return {"platform": "TikTok", "profile": user, "videos": videos,
                "note": "Profil istatistikleri user.info.stats; video metrikleri video.list scope'una bağlıdır. API'nin döndürmediği veriler eklenmez."}
    except RuntimeError as exc:
        return {"error": f"TikTok istatistikleri alınamadı: {exc}. Gerekli app review/scope'ları kontrol et."}


def run_social_report(platform: str, limit: int = 10) -> str:
    platform = str(platform or "").strip().lower()
    if platform in {"instagram", "ig", "meta"}:
        result = instagram_report()
    elif platform in {"tiktok", "tt"}:
        result = tiktok_report(limit)
    else:
        return "platform instagram veya tiktok olmalı."
    return json.dumps(result, ensure_ascii=False, indent=2)
