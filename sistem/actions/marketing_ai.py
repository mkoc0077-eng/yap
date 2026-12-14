"""Ad-copy drafts and Meta Marketing API reporting/approved campaign controls."""
from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import get_provider, config_path
from actions import growth_store


def create_ad_copy(*, platform: str, product: str, audience: str = "", offer: str = "", goal: str = "sales") -> dict[str, Any]:
    product = str(product or "").strip()
    if not product:
        raise ValueError("Reklam taslağı için ürün/hizmet adı gerekli.")
    audience = str(audience or "hedef kitlen").strip()
    offer = str(offer or "").strip()
    benefit = offer or "ürünün temel faydasını"
    hooks = [
        f"{audience} için {product}: {benefit} nasıl işe yarıyor?",
        f"{product} arayanlar için kısa bir not: önce bu faydaya bak.",
        f"Günlük kullanımda {product} ile farkı keşfet.",
    ]
    caption = f"{product} hakkında merak ettiklerini keşfet. {benefit}. Detayları incele."
    return {"platform": platform, "goal": goal, "audience": audience, "hooks": hooks,
            "caption_draft": caption, "cta_options": ["Ürünü incele", "Detayları gör", "Bize sor"],
            "review_note": "Özellik, fiyat, teslimat ve sağlık/performans iddialarını yayımdan önce doğrula; bu bir taslaktır."}


def _meta_settings() -> tuple[dict[str, Any], str, str]:
    cfg = get_provider("meta_ads")
    token = str(cfg.get("access_token", "") or "").strip()
    account = str(cfg.get("ad_account_id", "") or "").strip()
    if account and not account.startswith("act_"):
        account = "act_" + account
    version = str(cfg.get("api_version", "v26.0") or "v26.0")
    if not re.fullmatch(r"v\d+\.0", version):
        raise ValueError("Meta API sürümü vN.0 biçiminde olmalı.")
    if not token or not account:
        raise ValueError(f"Meta Ads bağlantısı eksik; access token/ad account ID gerekir. Yerel ayar: {config_path()}")
    return cfg, token, account


def _meta_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg, token, _ = _meta_settings()
    version = cfg.get("api_version", "v26.0")
    values = dict(params or {})
    url = f"https://graph.facebook.com/{version}/{path}?{urlencode(values)}"
    try:
        with urlopen(Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}), timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Meta API HTTP {exc.code}; token, ads_read izni ve reklam hesabını kontrol et.") from None
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Meta API bağlantısı başarısız ({type(exc).__name__}).") from None
    if isinstance(payload, dict) and payload.get("error"):
        message = str(payload["error"].get("message", "Meta API isteği reddedildi."))
        raise RuntimeError("Meta API: " + message[:250])
    return payload


def _action_total(items: list[dict[str, Any]], keys: tuple[str, ...]) -> float | None:
    # Prefer one canonical action type; summing purchase + omni_purchase can double-count.
    for key in keys:
        exact = [item for item in items if str(item.get("action_type", "")).lower() == key]
        if exact:
            try:
                return sum(float(item.get("value", 0)) for item in exact)
            except (TypeError, ValueError):
                return None
    for key in keys:
        matches = [item for item in items if str(item.get("action_type", "")).lower().endswith("." + key)]
        if len(matches) == 1:
            try:
                return float(matches[0].get("value", 0))
            except (TypeError, ValueError):
                return None
    return None


def summarize_meta_campaigns(payload: dict[str, Any]) -> list[dict[str, Any]]:
    results = []
    for row in payload.get("data", []) if isinstance(payload, dict) else []:
        if not isinstance(row, dict):
            continue
        insight_rows = row.get("insights", {}).get("data", []) if isinstance(row.get("insights"), dict) else []
        insight = insight_rows[0] if insight_rows else {}
        spend = float(insight["spend"]) if insight.get("spend") not in (None, "") else None
        actions = insight.get("actions") or []
        action_values = insight.get("action_values") or []
        purchases = _action_total(actions, ("omni_purchase", "purchase"))
        purchase_value = _action_total(action_values, ("omni_purchase", "purchase"))
        results.append({
            "id": row.get("id"), "name": row.get("name"), "status": row.get("effective_status") or row.get("status"),
            "daily_budget_minor": row.get("daily_budget"), "spend": spend,
            "impressions": insight.get("impressions"), "clicks": insight.get("clicks"),
            "purchases": purchases,
            "purchase_value": purchase_value,
            "roas": round(purchase_value / spend, 3) if purchase_value is not None and spend and spend > 0 else None,
            "purchase_cpa": round(spend / purchases, 2) if spend is not None and purchases and purchases > 0 else None,
        })
    return results


def meta_campaign_report(date_preset: str = "last_7d") -> dict[str, Any]:
    allowed = {"today", "yesterday", "last_7d", "last_14d", "last_30d", "this_month", "last_month"}
    if date_preset not in allowed:
        raise ValueError("date_preset today/yesterday/last_7d/last_14d/last_30d/this_month/last_month olmalı.")
    _, _, account = _meta_settings()
    fields = f"id,name,status,effective_status,daily_budget,lifetime_budget,insights.date_preset({date_preset}){{spend,impressions,clicks,actions,action_values}}"
    payload = _meta_get(f"{account}/campaigns", {"fields": fields, "limit": 50})
    cfg, _, _ = _meta_settings()
    return {"platform": "Meta Ads", "date_preset": date_preset, "currency": str(cfg.get("currency", "TRY")).upper(),
            "campaigns": summarize_meta_campaigns(payload), "paging": bool(payload.get("paging", {}).get("next")),
            "note": "ROAS/CPA yalnızca API'nin döndürdüğü purchase action/value alanları varsa hesaplanır; veri yoksa null kalır."}


def propose_meta_action(action: str, campaign_id: str, daily_budget: float | None = None) -> dict[str, Any]:
    action = action.lower().strip()
    if action not in {"pause", "activate", "set_budget"}:
        raise ValueError("Meta action pause/activate/set_budget olmalı.")
    campaign_id = str(campaign_id or "").strip()
    if not re.fullmatch(r"\d+", campaign_id):
        raise ValueError("Meta campaign ID sayısal olmalı.")
    cfg, _, account = _meta_settings()
    current = _meta_get(campaign_id, {"fields": "id,name,status,effective_status,daily_budget,lifetime_budget,account_id"})
    if str(current.get("account_id", "")) and str(current["account_id"]) != account.removeprefix("act_"):
        raise ValueError("Kampanya yapılandırılmış Meta reklam hesabına ait görünmüyor.")
    currency = str(cfg.get("currency", "TRY") or "TRY").upper()
    multiplier = int(cfg.get("minor_unit_multiplier", 100) or 100)
    if multiplier not in {1, 10, 100, 1000}:
        raise ValueError("minor_unit_multiplier 1, 10, 100 veya 1000 olmalı.")
    payload: dict[str, Any] = {"action": action, "campaign_id": campaign_id, "account": account,
                               "currency": currency, "minor_unit_multiplier": multiplier,
                               "current_status": current.get("effective_status") or current.get("status"),
                               "campaign_name": current.get("name", "")}
    if action == "set_budget":
        if daily_budget is None or float(daily_budget) <= 0:
            raise ValueError("Yeni günlük bütçe (hesap para biriminin ana birimiyle) pozitif olmalı.")
        payload["daily_budget"] = float(daily_budget)
        payload["daily_budget_minor"] = round(float(daily_budget) * multiplier)
    if action == "pause":
        details = "kampanyayı durdur"
    elif action == "activate":
        details = "kampanyayı yeniden etkinleştir"
    else:
        details = f"günlük bütçeyi {float(daily_budget):.2f} {currency} olarak değiştir"
    preview = (f"Meta Ads: '{payload['campaign_name']}' (ID {campaign_id}) için {details}. "
               f"Mevcut durum: {payload['current_status']}. Hesap: {account}.")
    if action == "set_budget":
        preview += f" Yeni bütçe: {float(daily_budget):.2f} {currency}/gün (API minor units: {payload['daily_budget_minor']})."
    proposal_id = growth_store.create_proposal("meta_campaign", payload, preview)
    return {"proposal_id": proposal_id, "preview": preview,
            "required_confirmation": "Jarvis bu tam işlemi kullanıcıya sesli olarak açıkladıktan sonra kullanıcı açıkça 'ONAYLIYORUM' derse onay aracı çağrılmalı. Teklif 15 dakika geçerli."}


def confirm_meta_action(proposal_id: str, confirmation_phrase: str) -> str:
    phrase = str(confirmation_phrase or "").strip().casefold().replace("i", "ı")
    if phrase != "onaylıyorum":
        return "İşlem yapılmadı. Tam ve ayrı kullanıcı onayı 'ONAYLIYORUM' olmalı."
    proposal = growth_store.get_proposal(proposal_id)
    if not proposal or proposal.get("action_type") != "meta_campaign" or proposal.get("status") != "pending":
        return "Teklif bulunamadı, süresi dolmuş veya kullanılmış. Önce güncel teklif oluştur."
    payload = proposal["payload"]
    growth_store.mark_proposal(proposal_id, "executing")
    try:
        cfg, token, _ = _meta_settings()
        version = cfg.get("api_version", "v26.0")
        action = payload["action"]
        form: dict[str, Any] = {}
        if action == "pause":
            form["status"] = "PAUSED"
        elif action == "activate":
            form["status"] = "ACTIVE"
        else:
            form["daily_budget"] = str(int(payload["daily_budget_minor"]))
        request = Request(f"https://graph.facebook.com/{version}/{payload['campaign_id']}",
                          data=urlencode(form).encode("utf-8"), method="POST",
                          headers={"Authorization": f"Bearer {token}",
                                   "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        with urlopen(request, timeout=25) as response:
            result = json.loads(response.read().decode("utf-8"))
        if result.get("error") or result.get("success") is False:
            raise RuntimeError("Meta kampanya değişikliği reddedildi.")
        growth_store.mark_proposal(proposal_id, "completed", "Meta API işlemi başarılı.")
        return f"Meta kampanya işlemi tamamlandı: {proposal['preview']}"
    except HTTPError as exc:
        growth_store.mark_proposal(proposal_id, "failed", f"HTTP {exc.code}")
        return f"Meta API HTTP {exc.code}; işlem tamamlanmadı. İzinleri ve kampanya durumunu kontrol et."
    except (URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
        growth_store.mark_proposal(proposal_id, "failed", type(exc).__name__)
        return f"Meta kampanya işlemi tamamlanmadı: {type(exc).__name__}."


def run_marketing_ai(args: dict[str, Any]) -> str:
    action = str(args.get("action", "draft_copy") or "draft_copy").lower()
    if action == "draft_copy":
        result = create_ad_copy(platform=str(args.get("platform", "Instagram")), product=str(args.get("product", "")),
                                audience=str(args.get("audience", "")), offer=str(args.get("offer", "")), goal=str(args.get("goal", "sales")))
        return json.dumps(result, ensure_ascii=False, indent=2)
    if action == "report":
        platform = str(args.get("platform", "meta")).lower()
        if platform not in {"meta", "facebook", "instagram"}:
            return "TikTok Ads kampanya raporu için TikTok for Business uygulaması ve onaylı advertiser API erişimi gerekiyor; bu sürümde canlı TikTok Ads çağrısı etkin değil."
        return json.dumps(meta_campaign_report(str(args.get("date_preset", "last_7d"))), ensure_ascii=False, indent=2)
    if action == "propose":
        proposal = propose_meta_action(str(args.get("campaign_action", "pause")), str(args.get("campaign_id", "")),
                                       float(args["daily_budget"]) if args.get("daily_budget") not in (None, "") else None)
        return json.dumps(proposal, ensure_ascii=False, indent=2)
    if action == "confirm":
        return confirm_meta_action(str(args.get("proposal_id", "")), str(args.get("confirmation_phrase", "")))
    return "Marketing action draft_copy/report/propose/confirm olmalı."
