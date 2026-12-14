"""Deterministic, low-cost business workflow for JARVIS.

No extra LLM call is made here. It composes existing local/API tools and stops
before irreversible or paid actions unless the user explicitly confirms.
"""
from __future__ import annotations

import json
from typing import Any

from actions.business_integrations import get_shopify_store, integration_status, load_integrations
from actions.product_research import calculate_product_economics
from actions.shopify_manager import check_store, create_product_draft, list_products, publish_product


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def run_autonomous_business(args: dict[str, Any]) -> str:
    """Run a bounded business workflow using existing integrations.

    mode=plan: read-only checks plus local economics.
    mode=run: also creates a Shopify DRAFT when product data is complete.
    publish: only when confirmation_phrase is exactly ONAYLIYORUM.
    """
    mode = str(args.get("mode", "plan") or "plan").strip().lower()
    if mode not in {"plan", "run"}:
        return "mode plan veya run olmalı."

    cfg = load_integrations()
    store_selector = str(args.get("store", "") or "").strip()
    result: dict[str, Any] = {
        "mode": mode,
        "steps": [],
        "warnings": [],
        "next": [],
    }

    # Local status is always cheap and never exposes credentials.
    result["steps"].append({"name": "integrations", "status": "ok", "detail": integration_status()})

    product = str(args.get("product", "") or "").strip()
    sale_price = _num(args.get("sale_price"))
    product_cost = _num(args.get("product_cost"))
    if product and sale_price > 0:
        economics = calculate_product_economics(
            sale_price=sale_price,
            product_cost=product_cost,
            shipping_cost=_num(args.get("shipping_cost")),
            ad_cost=_num(args.get("ad_cost")),
            platform_fee_rate=_num(args.get("platform_fee_rate")),
            other_costs=_num(args.get("other_costs")),
            competitor_price=(None if args.get("competitor_price") in (None, "") else _num(args.get("competitor_price"))),
        )
        result["steps"].append({"name": "unit_economics", "status": "ok", "data": economics})
        if economics["estimated_profit"] <= 0:
            result["warnings"].append("Tahmini birim kâr negatif; Shopify işlemi durdurulmadı ama yayın öncesi kontrol gerekli.")
    else:
        result["next"].append("Ürün kâr analizi için product, sale_price ve product_cost girin.")

    store = get_shopify_store(store_selector, cfg)
    if not store:
        result["warnings"].append("Shopify mağazası bağlı değil; mağaza adı/domain ve Admin API bağlantısı gerekli.")
        result["next"].append("Önce shopify_manager ile stores/check bağlantısını doğrulayın.")
        return json.dumps(result, ensure_ascii=False, indent=2)

    try:
        result["steps"].append({"name": "shopify_check", "status": "ok", "data": check_store(store_selector)})
        result["steps"].append({"name": "shopify_products", "status": "ok", "data": list_products(store_selector, int(args.get("limit", 10) or 10))})
    except Exception as exc:
        result["warnings"].append(f"Shopify okuma başarısız: {type(exc).__name__}.")
        return json.dumps(result, ensure_ascii=False, indent=2)

    if mode == "run":
        if not product or sale_price <= 0:
            result["next"].append("Taslak oluşturmak için product ve pozitif sale_price gerekli.")
        else:
            try:
                draft = create_product_draft(
                    store_selector=store_selector,
                    title=product,
                    description=str(args.get("description", "") or ""),
                    vendor=str(args.get("vendor", "") or ""),
                    product_type=str(args.get("product_type", "") or ""),
                    tags=args.get("tags", []) if isinstance(args.get("tags", []), list) else [x.strip() for x in str(args.get("tags", "")).split(",") if x.strip()],
                    price=sale_price,
                    currency=str(args.get("currency", "TRY") or "TRY"),
                )
                result["steps"].append({"name": "shopify_draft", "status": "ok", "data": draft})
                result["next"].append("Yayınlamak için dönen ürün ID'siyle confirmation_phrase=ONAYLIYORUM gönderin.")
                if str(args.get("publish", "")).lower() in {"1", "true", "yes", "evet"}:
                    confirmation = publish_product(
                        store_selector=store_selector,
                        product_id=str(draft["id"]),
                        confirmation_phrase=str(args.get("confirmation_phrase", "")),
                    )
                    result["steps"].append({"name": "shopify_publish", "status": confirmation.get("status"), "data": confirmation})
            except Exception as exc:
                result["warnings"].append(f"Shopify taslak işlemi başarısız: {type(exc).__name__}.")

    result["summary"] = "Otonom akış tamamlandı; ücretli veya geri döndürülemez işlem onaysız yapılmadı."
    return json.dumps(result, ensure_ascii=False, indent=2)
