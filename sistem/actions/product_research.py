"""Product signals and unit-economics analysis; never labels a product a guaranteed winner."""
from __future__ import annotations

import json
import math
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import get_provider, integration_status, config_path
from actions import growth_store
from actions.halal_policy import screen_business_text

_PINTEREST_REGIONS = {"US", "CA", "DE", "FR", "ES", "IT", "DE+AT+CH", "GB+IE", "IT+ES+PT+GR+MT", "PL+RO+HU+SK+CZ", "SE+DK+FI+NO", "NL+BE+LU", "AR", "BR", "CO", "MX", "MX+AR+CO+CL", "AU+NZ"}
_TREND_TYPES = {"growing", "monthly", "yearly", "seasonal"}


def calculate_product_economics(*, sale_price: float, product_cost: float, shipping_cost: float = 0,
                                ad_cost: float = 0, platform_fee_rate: float = 0,
                                other_costs: float = 0, competitor_price: float | None = None,
                                currency: str = "TRY") -> dict[str, Any]:
    vals = [sale_price, product_cost, shipping_cost, ad_cost, platform_fee_rate, other_costs]
    if any(not math.isfinite(float(v)) for v in vals):
        raise ValueError("Tüm maliyetler sonlu sayısal değer olmalı.")
    sale_price, product_cost, shipping_cost, ad_cost, platform_fee_rate, other_costs = map(float, vals)
    if sale_price <= 0 or min(product_cost, shipping_cost, ad_cost, other_costs) < 0:
        raise ValueError("Satış fiyatı 0'dan büyük; maliyetler 0 veya daha büyük olmalı.")
    if not 0 <= platform_fee_rate < 1:
        raise ValueError("Platform komisyon oranı 0 ile 1 arasında olmalı; ör. %12 için 0.12.")
    fee = sale_price * platform_fee_rate
    profit = sale_price - product_cost - shipping_cost - ad_cost - other_costs - fee
    break_even = (product_cost + shipping_cost + ad_cost + other_costs) / (1 - platform_fee_rate)
    result: dict[str, Any] = {
        "currency": currency.upper(), "sale_price": round(sale_price, 2),
        "product_cost": round(product_cost, 2), "shipping_cost": round(shipping_cost, 2),
        "ad_cost_per_sale": round(ad_cost, 2), "platform_fee": round(fee, 2),
        "other_costs": round(other_costs, 2), "estimated_profit": round(profit, 2),
        "estimated_margin_percent": round(profit / sale_price * 100, 2),
        "break_even_price": round(break_even, 2),
        "assessment": "tahmini kârlı" if profit > 0 else "tahmini zarar; fiyat/maliyetleri gözden geçir",
        "caveat": "Tahmindir; vergi, iade, kur, stok, gerçek reklam dönüşümü ve sağlayıcı fiyatı ayrıca doğrulanmalıdır.",
    }
    if competitor_price is not None:
        cp = float(competitor_price)
        if cp <= 0 or not math.isfinite(cp):
            raise ValueError("Rakip fiyatı pozitif bir sayı olmalı.")
        result["competitor_price"] = round(cp, 2)
        result["price_vs_competitor_percent"] = round((sale_price - cp) / cp * 100, 2)
    return result


def calculate_bundle_offer(*, sale_price: float, product_cost: float, shipping_cost: float,
                           platform_fee_rate: float, other_costs: float, bundle_quantity: int,
                           discount_percent: float, target_margin_percent: float,
                           currency: str) -> dict[str, Any]:
    """Estimate bundle-offer economics using only the supplied values; no I/O."""
    raw_values = {
        "sale_price": sale_price,
        "product_cost": product_cost,
        "shipping_cost": shipping_cost,
        "platform_fee_rate": platform_fee_rate,
        "other_costs": other_costs,
        "bundle_quantity": bundle_quantity,
        "discount_percent": discount_percent,
        "target_margin_percent": target_margin_percent,
    }
    try:
        values = {key: float(value) for key, value in raw_values.items()}
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Bundle hesaplaması için tüm sayısal girdiler zorunlu ve geçerli olmalı.") from exc
    if any(not math.isfinite(value) for value in values.values()):
        raise ValueError("Bundle hesaplaması girdileri sonlu sayısal değerler olmalı.")

    sale_price = values["sale_price"]
    product_cost = values["product_cost"]
    shipping_cost = values["shipping_cost"]
    platform_fee_rate = values["platform_fee_rate"]
    other_costs = values["other_costs"]
    quantity_value = values["bundle_quantity"]
    discount_percent = values["discount_percent"]
    target_margin_percent = values["target_margin_percent"]
    if sale_price <= 0:
        raise ValueError("Satış fiyatı 0'dan büyük olmalı.")
    if min(product_cost, shipping_cost, other_costs) < 0:
        raise ValueError("Ürün, kargo ve diğer maliyetler 0 veya daha büyük olmalı.")
    if not 0 <= platform_fee_rate < 1:
        raise ValueError("Platform komisyon oranı 0 dahil, 1 hariç aralıkta olmalı; ör. %12 için 0.12.")
    if not quantity_value.is_integer() or not 2 <= quantity_value <= 10:
        raise ValueError("bundle_quantity 2 ile 10 arasında tam sayı olmalı.")
    if not 0 <= discount_percent <= 80:
        raise ValueError("İndirim yüzdesi 0 ile 80 arasında olmalı.")
    if not 0 <= target_margin_percent <= 80:
        raise ValueError("Hedef marj yüzdesi 0 ile 80 arasında olmalı.")
    currency = str(currency or "").strip().upper()
    if not currency:
        raise ValueError("Para birimi zorunludur.")

    quantity = int(quantity_value)
    regular_total = sale_price * quantity
    offered_price = regular_total * (1 - discount_percent / 100)
    variable_costs = product_cost * quantity + shipping_cost + other_costs
    platform_fee = offered_price * platform_fee_rate
    order_cost = variable_costs + platform_fee
    profit = offered_price - order_cost
    margin_percent = profit / offered_price * 100

    target_denominator = 1 - platform_fee_rate - target_margin_percent / 100
    if target_denominator <= 0:
        raise ValueError("Hedef marj ve komisyon için hedef fiyat paydası pozitif olmalı.")
    target_price = variable_costs / target_denominator
    mathematical_max_discount = (1 - target_price / regular_total) * 100
    target_reachable_without_discount = mathematical_max_discount >= 0
    max_discount_percent = (
        min(80.0, mathematical_max_discount) if target_reachable_without_discount else None
    )

    separate_order_profit = sale_price - product_cost - shipping_cost - other_costs - sale_price * platform_fee_rate
    separate_orders_profit = separate_order_profit * quantity
    computed_values = (regular_total, offered_price, variable_costs, platform_fee, order_cost,
                       profit, margin_percent, target_price, separate_orders_profit)
    if any(not math.isfinite(value) for value in computed_values):
        raise ValueError("Bundle girdilerinin oluşturduğu hesap sonucu sonlu bir sayı olmalı.")
    result: dict[str, Any] = {
        "currency": currency,
        "bundle_quantity": quantity,
        "unit_sale_price": round(sale_price, 2),
        "regular_total": round(regular_total, 2),
        "discount_percent": round(discount_percent, 2),
        "offered_price": round(offered_price, 2),
        "product_cost_total": round(product_cost * quantity, 2),
        "shipping_cost_per_order": round(shipping_cost, 2),
        "other_costs_per_order": round(other_costs, 2),
        "platform_fee": round(platform_fee, 2),
        "order_cost": round(order_cost, 2),
        "estimated_bundle_profit": round(profit, 2),
        "estimated_bundle_margin_percent": round(margin_percent, 2),
        "target_margin_percent": round(target_margin_percent, 2),
        "target_price": round(target_price, 2),
        "target_margin_met_at_offer": margin_percent >= target_margin_percent,
        "target_reachable_without_discount": target_reachable_without_discount,
        "maximum_discount_percent": round(max_discount_percent, 2) if max_discount_percent is not None else None,
        "separate_orders_profit": round(separate_orders_profit, 2),
        "bundle_profit_vs_separate_orders": round(profit - separate_orders_profit, 2),
        "caveat": (
            "Bu yalnızca tahmindir; satış garantisi vermez. Shopify indirimlerini veya siparişlerini "
            "değiştirmez; API/LLM çağrısı ya da maliyeti yoktur."
        ),
    }
    return result


def fetch_pinterest_trends(region: str = "US", trend_type: str = "growing", limit: int = 10) -> dict[str, Any]:
    region, trend_type = str(region or "US").upper(), str(trend_type or "growing").lower()
    if region not in _PINTEREST_REGIONS:
        return {"error": f"Pinterest'in belgelenmiş bölge listesindeki değerlerden biri seçilmeli; '{region}' bu listede görünmüyor. Türkiye için bu API'den trend verisi vaat edemem."}
    if trend_type not in _TREND_TYPES:
        raise ValueError("trend_type growing/monthly/yearly/seasonal olmalı.")
    limit = max(1, min(int(limit), 50))
    token = str(get_provider("pinterest").get("access_token", "") or "").strip()
    if not token:
        return {"error": "Pinterest trend API'si bağlı değil. Önce geliştirici uygulaması/OAuth izni gerekir.", "config_path": str(config_path())}
    url = f"https://api.pinterest.com/v5/trends/keywords/{quote(region, safe='+')}/top/{trend_type}?{urlencode({'limit': limit})}"
    request = Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return {"error": f"Pinterest API HTTP {exc.code}; izinleri ve OAuth bağlantısını kontrol et."}
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"error": f"Pinterest trend verisi alınamadı: {type(exc).__name__}."}
    trends = body.get("trends", []) if isinstance(body, dict) else []
    return {"source": "Pinterest Trends API", "region": region, "trend_type": trend_type,
            "note": "Bu anahtar kelime sinyalleridir; tek başına ürünün satış başarısını kanıtlamaz.",
            "trends": [{k: item.get(k) for k in ("keyword", "pct_growth_wow", "pct_growth_mom", "pct_growth_yoy", "has_prediction") if k in item} for item in trends if isinstance(item, dict)]}


def run_product_research(args: dict[str, Any]) -> str:
    action = str(args.get("action", "status") or "status").lower()
    if action in {"status", "sources"}:
        return integration_status()
    if action in {"discover", "trends"}:
        data = fetch_pinterest_trends(args.get("region", "US"), args.get("trend_type", "growing"), args.get("limit", 10))
        if "error" in data:
            return data["error"] + "\nGoogle Trends API'si sınırlı alpha erişiminde; Amazon ve AliExpress verisi ise kendi onaylı satıcı/affiliate API yetkileri olmadan alınamaz."
        return json.dumps(data, ensure_ascii=False, indent=2)
    if action == "analyze":
        halal = screen_business_text(
            product=args.get("product", ""),
            niche=args.get("niche", ""),
            description=args.get("notes", ""),
            strict=True,
        )
        if halal["status"] == "blocked":
            return json.dumps({
                "status": "blocked_by_halal_screen",
                "halal_screen": halal,
                "note": "Ürün kâr hesabı ve yerel kayıt yapılmadı.",
            }, ensure_ascii=False, indent=2)
        result = calculate_product_economics(
            sale_price=float(args.get("sale_price", 0)), product_cost=float(args.get("product_cost", 0)),
            shipping_cost=float(args.get("shipping_cost", 0) or 0), ad_cost=float(args.get("ad_cost", 0) or 0),
            platform_fee_rate=float(args.get("platform_fee_rate", 0) or 0), other_costs=float(args.get("other_costs", 0) or 0),
            competitor_price=float(args["competitor_price"]) if args.get("competitor_price") not in (None, "") else None,
            currency=str(args.get("currency", "TRY")),
        )
        name = str(args.get("product", "")).strip()
        if name:
            result["product_id"] = growth_store.save_product({
                "name": name, "niche": args.get("niche", ""), "currency": result["currency"],
                "sale_price": result["sale_price"], "product_cost": result["product_cost"],
                "shipping_cost": result["shipping_cost"], "ad_cost": result["ad_cost_per_sale"],
                "platform_fee_rate": float(args.get("platform_fee_rate", 0) or 0),
                "other_costs": result["other_costs"], "competitor_price": result.get("competitor_price"),
                "profit": result["estimated_profit"], "margin_percent": result["estimated_margin_percent"],
                "source": "manual calculation", "notes": args.get("notes", ""),
            })
        return json.dumps(result, ensure_ascii=False, indent=2)
    if action == "bundle_offer":
        result = calculate_bundle_offer(
            sale_price=args.get("sale_price"), product_cost=args.get("product_cost"),
            shipping_cost=args.get("shipping_cost"), platform_fee_rate=args.get("platform_fee_rate"),
            other_costs=args.get("other_costs"), bundle_quantity=args.get("bundle_quantity"),
            discount_percent=args.get("discount_percent"),
            target_margin_percent=args.get("target_margin_percent"), currency=args.get("currency"),
        )
        return json.dumps(result, ensure_ascii=False, indent=2)
    if action == "list":
        return json.dumps(growth_store.list_products(args.get("limit", 20)), ensure_ascii=False, indent=2) or "Henüz kayıtlı ürün yok."
    return "İşlem status/discover/analyze/bundle_offer/list olmalı."
