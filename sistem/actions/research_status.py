"""Safe progress and timeout helpers for opportunity research tool calls."""
from __future__ import annotations

import json
from typing import Any

AGENT_TOOL_TIMEOUT_SECONDS = 60
RESEARCH_AGENT_TIMEOUT_SECONDS = 150


def is_research_tool(name: str, args: dict[str, Any] | None = None) -> bool:
    args = args or {}
    return (
        name == "lead_generation"
        and str(args.get("action", "")).strip().lower()
        in {"research_opportunities", "find_project_opportunities"}
    )


def is_confirmed_research(name: str, args: dict[str, Any] | None = None) -> bool:
    args = args or {}
    return is_research_tool(name, args) and str(
        args.get("confirmation_phrase", "")
    ).strip() == "ONAYLIYORUM"


def agent_tool_timeout(name: str, args: dict[str, Any] | None = None) -> int:
    """Give approved Google Search calls longer than ordinary local tools."""
    return (
        RESEARCH_AGENT_TIMEOUT_SECONDS
        if is_confirmed_research(name, args)
        else AGENT_TOOL_TIMEOUT_SECONDS
    )


def research_status_notice(result: Any) -> str:
    """Return a short status for the UI without showing private/raw tool payloads."""
    raw = str(result or "")
    folded = raw.casefold()
    if "bilgisayar bağlı değil" in folded or "ajanı bağlı değil" in folded:
        return "Bilgisayar ajanı bağlı değil; araştırma başlamadı."
    if "araştırma 150 saniyede tamamlanmadı" in folded:
        return "Araştırma zaman aşımına uğradı; sonuç alınmadı ve tamamlandı sayılmıyor."
    if "web sürümünde yok" in folded:
        return "Bu web modunda araştırma kapalı; arama başlamadı."
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return "Araştırma sonucu araca geri dönmedi; işlem tamamlanmış olarak doğrulanamadı."
    if not isinstance(payload, dict):
        return "Araştırma sonucu beklenen biçimde değil; işlem tamamlanmış olarak doğrulanamadı."

    status = str(payload.get("status") or "").strip()
    if status == "confirmation_required":
        return "Önizleme hazır; web araştırması henüz başlamadı, açık onay bekleniyor."
    if status == "project_details_required":
        return "Proje açıklaması eksik; web araştırması başlamadı."
    if status == "project_not_found":
        return "Proje portföyde bulunamadı; web araştırması başlamadı."
    if status == "gemini_not_configured":
        return "Gemini API ayarı eksik; web araştırması başlamadı."
    if status == "free_search_unavailable":
        code = str(payload.get("api_code") or "").strip()[:16]
        suffix = f" Tavily HTTP kodu: {code}." if code else ""
        return "Tavily ve DDGS ücretsiz kaynakları sonuç vermedi; ücretli/Google aramasına otomatik geçilmedi." + suffix
    if status == "research_complete":
        provider = str(payload.get("search_provider") or "")
        warnings = payload.get("search_warnings") or []
        suffix = " Uyarı: " + " ".join(str(item) for item in warnings[:2]) if warnings else ""
        if provider == "free":
            report = " Markdown raporu dosyaya kaydedildi." if payload.get("report_path") else " Rapor dosyası kaydedilemedi."
            return "Tavily anahtarsız araması tamamlandı; Google Search grounding ve Gemini araştırma özeti kullanılmadı, kaynaklı sonuç Jarwis yanıtında hazır." + report + suffix
        if provider == "both":
            return "Tavily/DDGS ücretsiz araması ve Google Search tamamlandı; kaynaklı sonuç Jarwis yanıtında hazır." + suffix
        report = " Markdown raporu dosyaya kaydedildi." if payload.get("report_path") else " Rapor dosyası kaydedilemedi."
        return "Web araştırması tamamlandı; kaynaklı sonuç Jarwis yanıtında hazır." + report + suffix
    if status == "no_verified_sources":
        return "Arama tamamlandı ancak doğrulanmış kaynak dönmedi; aday kaydedilmedi."
    if status == "empty_result":
        return "Araştırma çağrısı tamamlandı ancak boş yanıt verdi."
    if status == "research_failed":
        category = str(payload.get("error_category") or "unknown")[:32]
        code = str(payload.get("api_code") or "").strip()[:16]
        detail = f" kategori={category}"
        if code:
            detail += f", kod={code}"
        return "Araştırma tamamlanamadı; sonuç alınmadı (" + detail.strip() + ")."
    return "Araştırma durumu: " + (status[:64] or "belirsiz") + "."
