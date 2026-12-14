"""Conservative halal-business pre-screening for growth workflows.

This is a keyword/risk pre-screen, not a religious ruling. It prevents obvious
categories from entering automated drafts and sends ambiguous cases to review.
"""
from __future__ import annotations

import json
import re
from typing import Any


_BLOCKED = {
    "kumar": ("kumar", "casino", "bahis", "bet", "slot", "rulet", "poker"),
    "alkol": ("alkol", "alkollü", "şarap", "bira", "viski", "votka", "rakı"),
    "domuz": ("domuz", "porcine", "pork", "şaraplı domuz"),
    "yetişkin_cinsel_ürün": ("porno", "pornograf", "escort", "fuhuş", "yetişkin içerik"),
    "uyuşturucu": ("uyuşturucu", "kokain", "eroin", "esrar", "mdma"),
    "faizli_ürün": ("faizli kredi", "tefeci", "interest loan", "riba", "faiz geliri"),
    "aldatma": ("sahte yorum", "sahte takipçi", "garantili zenginlik", "ponzi", "piramit"),
}

_REVIEW = {
    "tütün": ("sigara", "tütün", "nikotin", "vape", "elektronik sigara"),
    "silah": ("silah", "tabanca", "tüfek", "mühimmat", "weapon"),
    "finans": ("kripto", "forex", "opsiyon", "kaldıraç", "hisse", "yatırım fonu"),
    "hayvansal_icerik": ("jelatin", "kolajen", "hayvansal", "et ürünü"),
    "tıbbi_iddia": ("tedavi eder", "mucize", "kanseri iyileştir", "hastalık iyileştirir"),
}


def _matches(text: str, groups: dict[str, tuple[str, ...]]) -> list[dict[str, str]]:
    folded = text.casefold()
    found = []
    for category, terms in groups.items():
        terms_found = sorted({term for term in terms if term.casefold() in folded})
        if terms_found:
            found.append({"category": category, "terms": ", ".join(terms_found)})
    return found


def screen_business_text(*, product: str = "", niche: str = "", description: str = "",
                         audience: str = "", content: str = "", strict: bool = True) -> dict[str, Any]:
    text = " ".join(str(value or "") for value in (product, niche, description, audience, content)).strip()
    if not text:
        return {"status": "insufficient_information", "risk_level": "unknown", "matches": [],
                "note": "Helal ön tarama için ürün, niş veya açıklama gerekir."}
    blocked = _matches(text, _BLOCKED)
    review = _matches(text, _REVIEW)
    if blocked:
        status, risk = "blocked", "high"
        action = "Bu teklif otomatik iş akışına alınmadı. Ürünü/mesajı değiştir veya yetkin bir uzmana danış."
    elif review:
        status, risk = "review", "medium"
        action = "Otomatik yayın ve harici hesap işlemi yapılmadı. İçeriği, kaynağı ve uygunluğu insan incelemesine gönder."
    else:
        status, risk = "screened_ok", "low"
        action = "Anahtar kelime ön taramasında açık risk bulunmadı; bu bir dini hüküm veya satış garantisi değildir."
    if not strict and status == "blocked":
        action = "Risk bulundu. Sadece taslak/analiz üretilebilir; yayınlama ve hesap işlemi yapılmaz."
    return {
        "status": status,
        "risk_level": risk,
        "matches": blocked + review,
        "action": action,
        "strict": bool(strict),
        "disclaimer": "Bu heuristik bir ön taramadır; helal/haram konusunda nihai dini hüküm değildir.",
    }


def run_halal_screen(args: dict[str, Any]) -> str:
    result = screen_business_text(
        product=args.get("product", ""), niche=args.get("niche", ""),
        description=args.get("description", ""), audience=args.get("audience", ""),
        content=args.get("content", ""), strict=bool(args.get("strict", True)),
    )
    return json.dumps(result, ensure_ascii=False, indent=2)
