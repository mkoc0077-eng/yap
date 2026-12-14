"""Shopify Admin GraphQL connector with explicit confirmation for live writes."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import load_integrations, get_shopify_store, config_path
from actions import growth_store

_DOMAIN = re.compile(r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$", re.I)
_API_VERSION = re.compile(r"^20\d\d-(01|04|07|10)$")
_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def _http_error_detail(exc: HTTPError) -> str:
    """Extract a safe Shopify error label without echoing credentials."""
    try:
        payload = json.loads(exc.read().decode("utf-8", errors="replace"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    if isinstance(payload, dict):
        for key in ("error", "error_description", "message"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()[:180]
        errors = payload.get("errors")
        if isinstance(errors, str) and errors.strip():
            return errors.strip()[:180]
    return "Shopify isteği reddetti"


def _resolve_store(selector: str) -> dict[str, Any]:
    cfg = load_integrations()
    store = get_shopify_store(selector, cfg)
    if not store:
        stores = cfg.get("shopify", {}).get("stores", [])
        if not stores:
            raise ValueError(f"Shopify mağazası tanımlı değil. Yerel ayar dosyası: {config_path()}")
        # Tek mağazalı kullanımda model "Shopify" gibi genel bir selector
        # gönderebilir. Kullanıcıyı config düzenlemeye zorlamadan tek mağazayı seç.
        valid_stores = [s for s in stores if isinstance(s, dict) and str(s.get("domain", "")).strip()]
        if len(valid_stores) == 1:
            store = valid_stores[0]
        else:
            raise ValueError("Mağaza adı/domain bulunamadı. Önce config dosyasındaki shopify.stores alanına mağaza ekle.")
    domain = str(store.get("domain", "")).strip().lower()
    if not _DOMAIN.fullmatch(domain):
        raise ValueError("Shopify domain 'magaza.myshopify.com' biçiminde olmalı.")
    has_static_token = bool(str(store.get("admin_access_token", "") or "").strip())
    has_client_credentials = bool(str(store.get("client_id", "") or "").strip()) and bool(str(store.get("client_secret", "") or "").strip())
    if not has_static_token and not has_client_credentials:
        raise ValueError("Shopify Admin API erişimi eksik. Client ID + Client Secret veya eski Admin API access token girin.")
    version = str(store.get("api_version") or cfg.get("shopify", {}).get("api_version", "2026-07"))
    if not _API_VERSION.fullmatch(version):
        raise ValueError("Shopify API sürümü YYYY-MM, desteklenen sabit çeyrek sürümü olmalı.")
    store["domain"], store["api_version"] = domain, version
    return store


def _access_token(store: dict[str, Any]) -> str:
    """Return a static token or exchange new Shopify client credentials."""
    static = str(store.get("admin_access_token", "") or "").strip()
    if static:
        return static
    domain = str(store["domain"])
    client_id = str(store.get("client_id", "") or "").strip()
    client_secret = str(store.get("client_secret", "") or "").strip()
    if not client_id or not client_secret:
        raise ValueError("Shopify Client ID ve Client Secret birlikte gerekli.")
    cached = _TOKEN_CACHE.get(domain)
    if cached and cached[1] > time.time() + 60:
        return cached[0]
    endpoint = f"https://{domain}/admin/oauth/access_token"
    body = urlencode({
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }).encode("utf-8")
    request = Request(endpoint, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = _http_error_detail(exc)
        if "shop_not_permitted" in detail:
            detail = "Uygulama ve mağaza aynı Shopify kuruluşunda değil veya uygulama mağazaya kurulmamış"
        raise RuntimeError(f"Shopify kimlik doğrulama HTTP {exc.code}: {detail}.") from None
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Shopify kimlik doğrulama başarısız ({type(exc).__name__}).") from None
    token = str(payload.get("access_token", "") or "").strip()
    if not token:
        raise RuntimeError("Shopify token üretmedi; uygulama aynı Shopify kuruluşundaki mağazaya kurulmuş olmalı.")
    expires_in = max(300, int(payload.get("expires_in", 86399) or 86399))
    _TOKEN_CACHE[domain] = (token, time.time() + expires_in)
    return token


def _graphql(store: dict[str, Any], query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    endpoint = f"https://{store['domain']}/admin/api/{store['api_version']}/graphql.json"
    body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    request = Request(endpoint, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "X-Shopify-Access-Token": _access_token(store),
    })
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Shopify API HTTP {exc.code}: {_http_error_detail(exc)}. Mağaza, uygulama kurulumu ve scope izinlerini kontrol et.") from None
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Shopify bağlantısı başarısız ({type(exc).__name__}).") from None
    if payload.get("errors"):
        messages = "; ".join(str(err.get("message", "GraphQL hatası")) for err in payload["errors"] if isinstance(err, dict))
        raise RuntimeError("Shopify GraphQL: " + (messages or "istek reddedildi."))
    return payload.get("data", {})


def _store_connected(store: dict[str, Any]) -> bool:
    static = bool(str(store.get("admin_access_token", "") or "").strip())
    client = bool(str(store.get("client_id", "") or "").strip())
    secret = bool(str(store.get("client_secret", "") or "").strip())
    return static or (client and secret)


def configured_stores() -> list[dict[str, str]]:
    cfg = load_integrations()
    stores = cfg.get("shopify", {}).get("stores", [])
    return [{"name": str(s.get("name") or s.get("domain") or "Adsız"), "domain": str(s.get("domain", "")),
             "connected": _store_connected(s)}
            for s in stores if isinstance(s, dict)]


def check_store(selector: str) -> dict[str, Any]:
    store = _resolve_store(selector)
    data = _graphql(store, "query { shop { name myshopifyDomain } }")
    shop = data.get("shop", {})
    return {"name": shop.get("name"), "domain": shop.get("myshopifyDomain"), "api_version": store["api_version"], "status": "connected"}


def create_product_draft(*, store_selector: str, title: str, description: str = "", vendor: str = "",
                         product_type: str = "", tags: list[str] | None = None, price: float | None = None,
                         currency: str = "TRY", image_urls: Any = None,
                         video_urls: Any = None) -> dict[str, Any]:
    title = str(title or "").strip()
    if not title:
        raise ValueError("Ürün başlığı gerekli.")
    if price is not None and float(price) <= 0:
        raise ValueError("Ürün fiyatı 0'dan büyük olmalı.")
    store = _resolve_store(store_selector)
    product = {"title": title, "descriptionHtml": str(description or ""), "status": "DRAFT"}
    if vendor:
        product["vendor"] = str(vendor)[:255]
    if product_type:
        product["productType"] = str(product_type)[:255]
    if tags:
        product["tags"] = [str(tag).strip()[:100] for tag in tags if str(tag).strip()][:20]
    images = _media_urls(image_urls, "image_urls")
    videos = _media_urls(video_urls, "video_urls")
    media = ([{"originalSource": url, "mediaContentType": "IMAGE", "alt": f"{title} ürün fotoğrafı {index}"}
              for index, url in enumerate(images, start=1)]
             + [{"originalSource": url, "mediaContentType": "EXTERNAL_VIDEO", "alt": f"{title} ürün videosu {index}"}
                for index, url in enumerate(videos, start=1)])
    create_mutation = """mutation CreateDraft($product: ProductCreateInput!, $media: [CreateMediaInput!]) {
      productCreate(product: $product, media: $media) {
        product {
          id title status
          media(first: 20) { nodes { id alt mediaContentType status } }
          variants(first: 1) { nodes { id price } }
        }
        userErrors { field message }
      }
    }"""
    data = _graphql(store, create_mutation, {"product": product, "media": media})
    result = data.get("productCreate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify ürün taslağı oluşturulamadı: " + "; ".join(str(e.get("message", "")) for e in errors))
    created = result.get("product") or {}
    if not created.get("id"):
        raise RuntimeError("Shopify ürün taslağı oluşturuldu yanıtı eksik.")
    variant_nodes = (created.get("variants") or {}).get("nodes", [])
    price_note = ""
    if price is not None:
        if not variant_nodes or not variant_nodes[0].get("id"):
            price_note = " Varsayılan varyant kimliği alınamadığından fiyat Shopify'da ayarlanmadı; yönetim panelinde kontrol et."
        else:
            update_mutation = """mutation SetDraftPrice($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
              productVariantsBulkUpdate(productId: $productId, variants: $variants) {
                productVariants { id price }
                userErrors { field message }
              }
            }"""
            update_data = _graphql(store, update_mutation, {
                "productId": created["id"],
                "variants": [{"id": variant_nodes[0]["id"], "price": f"{float(price):.2f}"}],
            })
            update_result = update_data.get("productVariantsBulkUpdate", {})
            update_errors = update_result.get("userErrors", [])
            if update_errors:
                price_note = " Ürün taslağı açıldı fakat fiyat güncellenemedi: " + "; ".join(str(e.get("message", "")) for e in update_errors)
    product_id = growth_store.save_product({
        "name": title, "niche": product_type, "currency": currency,
        "sale_price": price, "product_cost": 0, "shipping_cost": 0, "ad_cost": 0,
        "source": "Shopify draft", "notes": f"{store.get('name') or store['domain']} | {created['id']}",
    })
    created_media = (created.get("media") or {}).get("nodes", [])
    return {"id": created["id"], "title": created.get("title", title), "status": "DRAFT",
            "store": store.get("name") or store["domain"], "local_product_id": product_id,
            "price": price, "currency": currency.upper(), "media": created_media,
            "message": "Ürün Shopify'da yayına alınmamış taslak olarak oluşturuldu." + price_note}


def list_products(store_selector: str, limit: int = 10) -> list[dict[str, Any]]:
    store = _resolve_store(store_selector)
    limit = max(1, min(int(limit), 50))
    query = """query Products($first: Int!) {
      products(first: $first, sortKey: UPDATED_AT, reverse: true) {
        nodes { id title status productType variants(first: 1) { nodes { price } } }
      }
    }"""
    result = _graphql(store, query, {"first": limit}).get("products", {}).get("nodes", [])
    return [{"id": p.get("id"), "title": p.get("title"), "status": p.get("status"),
             "product_type": p.get("productType"),
             "price": ((p.get("variants") or {}).get("nodes") or [{}])[0].get("price")}
            for p in result]


def publish_product(*, store_selector: str, product_id: str, confirmation_phrase: str) -> dict[str, Any]:
    """Publish an existing product only after the exact user confirmation."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_published", "message": "Ürün yayınlanmadı. Yayınlamak için tam olarak ONAYLIYORUM yazılmalı."}
    product_id = str(product_id or "").strip()
    if not product_id:
        raise ValueError("Yayınlanacak Shopify ürün ID'si gerekli.")
    store = _resolve_store(store_selector)
    mutation = """mutation PublishProduct($input: ProductInput!) {
      productUpdate(input: $input) {
        product { id title status }
        userErrors { field message }
      }
    }"""
    data = _graphql(store, mutation, {"input": {"id": product_id, "status": "ACTIVE"}})
    result = data.get("productUpdate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify ürünü yayınlanamadı: " + "; ".join(str(e.get("message", "")) for e in errors))
    product = result.get("product") or {}
    if not product.get("id"):
        raise RuntimeError("Shopify yayın yanıtı eksik.")
    return {"status": "published", "id": product.get("id"), "title": product.get("title"),
            "product_status": product.get("status"), "message": "Shopify ürünü yayına alındı."}


def inventory_report(store_selector: str, limit: int = 50) -> list[dict[str, Any]]:
    """Read product variant inventory without changing the store."""
    store = _resolve_store(store_selector)
    limit = max(1, min(int(limit), 100))
    query = """query Inventory($first: Int!) {
      productVariants(first: $first, sortKey: UPDATED_AT, reverse: true) {
        nodes { id title sku inventoryQuantity inventoryItem { id } product { id title } }
      }
    }"""
    nodes = _graphql(store, query, {"first": limit}).get("productVariants", {}).get("nodes", [])
    return [{"variant_id": n.get("id"), "product_id": (n.get("product") or {}).get("id"),
             "product": (n.get("product") or {}).get("title"), "variant": n.get("title"),
             "sku": n.get("sku"), "quantity": n.get("inventoryQuantity"),
             "inventory_item_id": (n.get("inventoryItem") or {}).get("id")}
            for n in nodes]


def update_inventory(*, store_selector: str, inventory_item_id: str, location_id: str,
                     quantity: int, confirmation_phrase: str) -> dict[str, Any]:
    """Set inventory only after the exact confirmation phrase."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_updated", "message": "Stok değiştirilmedi. Değiştirmek için tam olarak ONAYLIYORUM yazılmalı."}
    if not inventory_item_id or not location_id:
        raise ValueError("inventory_item_id ve location_id gerekli. Önce stok raporunu çalıştırın.")
    if int(quantity) < 0:
        raise ValueError("Stok miktarı negatif olamaz.")
    store = _resolve_store(store_selector)
    mutation = """mutation SetInventory($input: InventorySetQuantitiesInput!) {
      inventorySetQuantities(input: $input) {
        inventoryLevels { quantities { name quantity } }
        userErrors { field message }
      }
    }"""
    data = _graphql(store, mutation, {"input": {
        "name": "available", "reason": "correction", "ignoreCompareQuantity": True,
        "quantities": [{"inventoryItemId": inventory_item_id, "locationId": location_id,
                         "quantity": int(quantity)}],
    }})
    result = data.get("inventorySetQuantities", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify stok güncellenemedi: " + "; ".join(str(e.get("message", "")) for e in errors))
    return {"status": "updated", "inventory_item_id": inventory_item_id, "quantity": int(quantity),
            "message": "Shopify stok miktarı güncellendi."}


def update_variant_price(*, store_selector: str, product_id: str, variant_id: str,
                         price: float, confirmation_phrase: str) -> dict[str, Any]:
    """Update a variant price only after the exact confirmation phrase."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_updated", "message": "Fiyat değiştirilmedi. Değiştirmek için tam olarak ONAYLIYORUM yazılmalı."}
    if not product_id or not variant_id or float(price) <= 0:
        raise ValueError("product_id, variant_id ve pozitif fiyat gerekli.")
    store = _resolve_store(store_selector)
    mutation = """mutation SetPrice($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
      productVariantsBulkUpdate(productId: $productId, variants: $variants) {
        productVariants { id price }
        userErrors { field message }
      }
    }"""
    data = _graphql(store, mutation, {"productId": product_id,
                                      "variants": [{"id": variant_id, "price": f"{float(price):.2f}"}]})
    result = data.get("productVariantsBulkUpdate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify fiyatı güncellenemedi: " + "; ".join(str(e.get("message", "")) for e in errors))
    return {"status": "updated", "variant_id": variant_id, "price": f"{float(price):.2f}",
            "message": "Shopify ürün fiyatı güncellendi."}


def list_orders(store_selector: str, limit: int = 20) -> list[dict[str, Any]]:
    """Read recent orders; this never creates, edits, captures, or refunds orders."""
    store = _resolve_store(store_selector)
    limit = max(1, min(int(limit), 50))
    query = """query Orders($first: Int!) {
      orders(first: $first, sortKey: CREATED_AT, reverse: true) {
        nodes { id name createdAt displayFinancialStatus displayFulfillmentStatus
          totalPriceSet { shopMoney { amount currencyCode } }
          fulfillments(first: 10) { status trackingInfo { number url company } }
        }
      }
    }"""
    nodes = _graphql(store, query, {"first": limit}).get("orders", {}).get("nodes", [])
    return [{"id": n.get("id"), "name": n.get("name"), "created_at": n.get("createdAt"),
             "financial_status": n.get("displayFinancialStatus"),
             "fulfillment_status": n.get("displayFulfillmentStatus"),
             "total": (n.get("totalPriceSet") or {}).get("shopMoney"),
             "fulfillments": n.get("fulfillments") or []} for n in nodes]


def shopify_daily_report(store_selector: str) -> dict[str, Any]:
    """Return a compact read-only store report."""
    store = _resolve_store(store_selector)
    return {"store": check_store(store_selector), "products": list_products(store_selector, 10),
            "inventory": inventory_report(store_selector, 20), "orders": list_orders(store_selector, 20),
            "note": "Bu rapor yalnızca okuma yapar; mağazada değişiklik yapmaz."}


def _shopify_report_directory() -> Path:
    override = os.environ.get("JARVIS_SHOPIFY_REPORT_DIR")
    if override:
        directory = Path(override).expanduser()
    else:
        try:
            import app_paths
            if app_paths.IS_FROZEN:
                directory = app_paths.data_dir() / "shopify_reports"
            else:
                local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
                directory = Path(local) / "JARVIS" / "shopify_reports"
        except Exception:
            local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            directory = Path(local) / "JARVIS" / "shopify_reports"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        if os.name != "nt":
            directory.chmod(0o700)
    except OSError:
        pass
    return directory


def _markdown_cell(value: Any) -> str:
    text = str(value if value is not None else "—")
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")[:240]


def _write_shopify_analysis_document(report: dict[str, Any], store: dict[str, Any],
                                     products: list[dict[str, Any]], variants: list[dict[str, Any]]) -> str | None:
    try:
        generated = datetime.now(timezone.utc)
        domain = str(store.get("domain") or "shopify-store")
        slug = re.sub(r"[^a-z0-9]+", "-", domain.casefold()).strip("-")[:70] or "shopify-store"
        path = _shopify_report_directory() / f"shopify-{slug}-{generated.strftime('%Y%m%d-%H%M%S-%f')}.md"
        inventory = report["inventory"]
        orders = report["orders"]
        lines = [
            "# Shopify Mağaza Analiz Raporu", "",
            f"- Mağaza: {_markdown_cell(store.get('name') or domain)}",
            f"- Rapor zamanı (UTC): {generated.strftime('%Y-%m-%d %H:%M:%S')}",
            "- Erişim: Salt okunur; mağazada hiçbir değişiklik yapılmadı.",
            "- Örneklem: En son güncellenen 10 ürün, 20 stok varyantı ve 20 sipariş.", "",
            "## Yönetici özeti", "",
            f"- Ürün örneği: {len(products)}; durumlar: {_markdown_cell(json.dumps(report['products']['status_counts'], ensure_ascii=False, sort_keys=True))}.",
            f"- Stok örneği: {inventory['out_of_stock_count']} varyant stokta yok; {inventory['low_stock_1_to_5_count']} varyantta 1–5 adet var.",
            f"- Sipariş örneği: {orders['sample_count']}; ödenmiş sipariş: {orders['paid_order_count']}; ödeme durumları: {_markdown_cell(json.dumps(orders['financial_status_counts'], ensure_ascii=False, sort_keys=True))}; teslimat durumları: {_markdown_cell(json.dumps(orders['fulfillment_status_counts'], ensure_ascii=False, sort_keys=True))}.",
            f"- Örnek sipariş tarih aralığı: {_markdown_cell(orders['date_from'])} — {_markdown_cell(orders['date_to'])}.", "",
            "## Ürün örneği", "",
            "| Ürün | Durum | Tür | Varyant fiyatı |", "|---|---|---|---|",
        ]
        for product in products:
            lines.append("| " + " | ".join(_markdown_cell(product.get(key)) for key in ("title", "status", "product_type", "price")) + " |")
        if not products:
            lines.append("| Bu örnekte ürün yok | — | — | — |")
        lines.extend(["", "## Stok uyarıları", "", "| Ürün | Varyant | SKU | Mevcut stok |", "|---|---|---|---:|"])
        alerts = [variant for variant in variants if isinstance(variant.get("inventoryQuantity"), (int, float))
                  and int(variant["inventoryQuantity"]) <= 5]
        for variant in alerts:
            product = variant.get("product") or {}
            lines.append("| " + " | ".join(_markdown_cell(value) for value in (
                product.get("title"), variant.get("title"), variant.get("sku"), variant.get("inventoryQuantity"))) + " |")
        if not alerts:
            lines.append("| Örneklenen varyantlarda 5 veya daha az stok yok | — | — | — |")
        lines.extend(["", "## Sipariş özeti", ""])
        lines.append("| Finansal durum | Adet |")
        lines.append("|---|---:|")
        for status, count in sorted(orders["financial_status_counts"].items()):
            lines.append(f"| {_markdown_cell(status)} | {count} |")
        lines.extend(["", "### Teslimat durumu", "", "| Durum | Adet |", "|---|---:|"])
        for status, count in sorted(orders["fulfillment_status_counts"].items()):
            lines.append(f"| {_markdown_cell(status)} | {count} |")
        lines.extend(["", "### Örnek sipariş toplamları", ""])
        lines.append("| Hesaplama | Para birimi | Tutar |")
        lines.append("|---|---|---:|")
        for currency, amount in sorted(orders["sample_order_total_by_currency"].items()):
            lines.append(f"| Örnek siparişlerin toplamı | {currency} | {amount:.2f} |")
        for currency, amount in sorted(orders["paid_order_total_by_currency"].items()):
            lines.append(f"| Durumu PAID olan siparişlerin toplamı | {currency} | {amount:.2f} |")
        if not orders["sample_order_total_by_currency"]:
            lines.append("| Tutar verisi yok | — | — |")
        lines.extend(["", "## Önerilen sonraki adımlar", ""])
        lines.extend(f"- {item}" for item in report["observations"])
        lines.extend([
            "- Stokta olmayan/azalan ürünleri kampanya veya ana sayfada öne çıkarmadan önce tedarik durumunu doğrula.",
            "- Taslak ürünleri yayımlamadan önce fotoğraf, açıklama, varyant ve fiyat alanlarını gözden geçir.",
            "- Sipariş ödeme ve teslimat durumlarını Shopify panelinde doğrula; Jarwis bu raporda sipariş/ödeme/kargo işlemi yapmaz.",
            "- Jarwis ürün/sayfa taslağı, HTTPS görsel/video galerisi ve yayımlanmamış tema kopyası hazırlayabilir; fiyat/stok değişikliği veya yayın için ayrıca açık `ONAYLIYORUM` gerekir.",
            "- Trafik/dönüşüm ve gerçek ürün kârlılığı için Shopify Analytics/reklam verisi ile ürün, kargo, vergi ve reklam maliyetleri ayrıca gerekir.",
            "", "## Kapsam ve sınırlamalar", "", report["limitations"],
            "Sipariş örneği tutarları iade/geri ödeme düşülmüş net gelir değildir. Bu rapor müşteri adı/e-postası, sipariş kimliği veya kargo takip bilgisi istemez ya da içermez.",
            "",
        ])
        path.write_text("\n".join(lines), encoding="utf-8")
        try:
            if os.name != "nt":
                path.chmod(0o600)
        except OSError:
            pass
        return str(path)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def analyze_shopify_store(store_selector: str) -> dict[str, Any]:
    """Return a privacy-minimized, read-only snapshot of a store's recent activity."""
    store = _resolve_store(store_selector)
    product_data = _graphql(store, """query RecentProducts {
      products(first: 10, sortKey: UPDATED_AT, reverse: true) {
        pageInfo { hasNextPage }
        nodes { title status productType variants(first: 1) { nodes { price } } }
      }
    }""")
    inventory_data = _graphql(store, """query RecentInventory {
      productVariants(first: 20, sortKey: UPDATED_AT, reverse: true) {
        pageInfo { hasNextPage }
        nodes { title sku inventoryQuantity product { title } }
      }
    }""")
    order_data = _graphql(store, """query RecentOrders {
      orders(first: 20, sortKey: CREATED_AT, reverse: true) {
        pageInfo { hasNextPage }
        nodes { createdAt displayFinancialStatus displayFulfillmentStatus
          totalPriceSet { shopMoney { amount currencyCode } }
        }
      }
    }""")

    products_connection = product_data.get("products") or {}
    inventory_connection = inventory_data.get("productVariants") or {}
    order_connection = order_data.get("orders") or {}
    raw_products = products_connection.get("nodes", [])
    variants = inventory_connection.get("nodes", [])
    products = [{
        "title": product.get("title"), "status": product.get("status"),
        "product_type": product.get("productType"),
        "price": (((product.get("variants") or {}).get("nodes") or [{}])[0].get("price")),
    } for product in raw_products]
    orders = order_connection.get("nodes", [])

    financial_counts: dict[str, int] = {}
    fulfillment_counts: dict[str, int] = {}
    all_order_totals: dict[str, float] = {}
    paid_order_totals: dict[str, float] = {}
    paid_order_count = 0
    order_dates: list[str] = []
    for order in orders:
        financial = str(order.get("displayFinancialStatus") or "UNKNOWN").upper()
        fulfillment = str(order.get("displayFulfillmentStatus") or "UNKNOWN").upper()
        financial_counts[financial] = financial_counts.get(financial, 0) + 1
        fulfillment_counts[fulfillment] = fulfillment_counts.get(fulfillment, 0) + 1
        if order.get("createdAt"):
            order_dates.append(str(order["createdAt"]))
        money = ((order.get("totalPriceSet") or {}).get("shopMoney") or {})
        currency = str(money.get("currencyCode") or "").upper()
        try:
            amount = float(money.get("amount"))
        except (TypeError, ValueError):
            continue
        if currency:
            all_order_totals[currency] = all_order_totals.get(currency, 0.0) + amount
            if financial == "PAID":
                paid_order_totals[currency] = paid_order_totals.get(currency, 0.0) + amount
        if financial == "PAID":
            paid_order_count += 1

    quantities: list[int] = []
    for variant in variants:
        try:
            quantity = variant.get("inventoryQuantity")
            if quantity is not None:
                quantities.append(int(quantity))
        except (TypeError, ValueError):
            continue

    product_status_counts: dict[str, int] = {}
    for product in products:
        status = str(product.get("status") or "UNKNOWN").upper()
        product_status_counts[status] = product_status_counts.get(status, 0) + 1

    out_of_stock = sum(quantity <= 0 for quantity in quantities)
    low_stock = sum(1 <= quantity <= 5 for quantity in quantities)
    inventory_alerts = []
    for variant in variants:
        try:
            quantity = int(variant.get("inventoryQuantity"))
        except (TypeError, ValueError):
            continue
        if quantity <= 5:
            product = variant.get("product") or {}
            inventory_alerts.append({
                "product": str(product.get("title") or "Ürün adı yok")[:160],
                "variant": str(variant.get("title") or "Varyant adı yok")[:160],
                "sku": str(variant.get("sku") or "")[:80],
                "quantity": quantity,
                "severity": "out_of_stock" if quantity <= 0 else "low_stock",
            })
    observations = []
    if out_of_stock:
        observations.append(f"Örneklenen varyantların {out_of_stock} tanesinde stok sıfır veya negatif; ürünleri kontrol et.")
    if low_stock:
        observations.append(f"Örneklenen varyantların {low_stock} tanesinde stok 1–5 arası; yeniden sipariş gereksinimini kontrol et.")
    if financial_counts.get("PENDING", 0):
        observations.append(f"Son sipariş örneğinde {financial_counts['PENDING']} siparişin ödemesi beklemede.")
    if fulfillment_counts.get("UNFULFILLED", 0) or fulfillment_counts.get("PARTIALLY_FULFILLED", 0):
        waiting = fulfillment_counts.get("UNFULFILLED", 0) + fulfillment_counts.get("PARTIALLY_FULFILLED", 0)
        observations.append(f"Son sipariş örneğinde {waiting} siparişin teslimat/fulfillment durumu tamamlanmamış; ödemeyi ve kargo kaydını Shopify'da doğrula.")
    draft_products = product_status_counts.get("DRAFT", 0)
    if draft_products:
        observations.append(f"Ürün örneğinde {draft_products} taslak ürün var; yayımdan önce fiyat, açıklama ve medya kontrolü önerilir.")
    if not orders:
        observations.append("Son sipariş örneği boş; mağaza erişimini ve seçilen mağazayı kontrol et.")
    if not observations:
        observations.append("Bu sınırlı örnekte belirgin stok alarmı veya bekleyen ödeme görülmedi; bu, kârlılık ya da talep garantisi değildir.")

    report = {
        "platform": "Shopify",
        "read_only": True,
        "store": {"name": str(store.get("name") or store.get("domain") or "Shopify"),
                  "domain": str(store.get("domain") or "")},
        "sample_limits": {"products": 10, "inventory_variants": 20, "recent_orders": 20},
        "more_records_available": {
            "products": bool((products_connection.get("pageInfo") or {}).get("hasNextPage")),
            "inventory_variants": bool((inventory_connection.get("pageInfo") or {}).get("hasNextPage")),
            "orders": bool((order_connection.get("pageInfo") or {}).get("hasNextPage")),
        },
        "products": {"sample_count": len(products), "status_counts": product_status_counts, "items": products},
        "inventory": {"sample_count": len(variants), "quantity_values_read": len(quantities),
                      "out_of_stock_count": out_of_stock, "low_stock_1_to_5_count": low_stock,
                      "low_stock_threshold": 5, "alerts": inventory_alerts},
        "orders": {"sample_count": len(orders), "financial_status_counts": financial_counts,
                   "fulfillment_status_counts": fulfillment_counts, "paid_order_count": paid_order_count,
                   "sample_order_total_by_currency": {key: round(value, 2) for key, value in all_order_totals.items()},
                   "paid_order_total_by_currency": {key: round(value, 2) for key, value in paid_order_totals.items()},
                   "date_from": min(order_dates) if order_dates else None,
                   "date_to": max(order_dates) if order_dates else None},
        "observations": observations,
        "limitations": "Son güncellenen en fazla 10 ürün, 20 varyant ve 20 sipariş örneklenir. Sipariş tutarları net gelir değildir; iadeler, trafik, dönüşüm oranı, reklam ilişkilendirmesi ve ürün maliyeti bu raporda hesaplanmaz.",
    }
    report["report_path"] = _write_shopify_analysis_document(report, store, products, variants)
    if not report["report_path"]:
        report["document_warning"] = "Analiz alındı ancak yerel Markdown belgesi yazılamadı."
    return report


def store_setup_plan(*, store_selector: str = "", brand_name: str = "", niche: str = "") -> dict[str, Any]:
    """Prepare a separate, local-only Shopify launch checklist and content plan."""
    store = None
    if store_selector:
        store = _resolve_store(store_selector)
    brand = str(brand_name or "Marka adı bekleniyor").strip()
    category = str(niche or "Niş belirtilmedi").strip()
    return {
        "type": "shopify_store_setup_plan",
        "store": (store or {}).get("name") or (store or {}).get("domain") or "mevcut mağaza seçilmedi",
        "brand": brand,
        "niche": category,
        "automatic_drafts": {
            "theme_brief": "Ana sayfa, hero alanı, fayda blokları, SSS ve güven unsurları",
            "pages": ["Hakkımızda", "İletişim", "Kargo ve Teslimat", "İade ve Değişim", "Gizlilik"],
            "collections": [f"{category} Yeni Ürünler", "Çok Satanlar", "Kampanyalar"],
            "seo": "Anahtar kelime, meta başlık, meta açıklama ve ürün URL kontrol listesi",
            "bulk_products": "Ürün başlığı, açıklama, etiket, fiyat ve taslak içe aktarma planı",
        },
        "manual_or_owner_actions": [
            "Shopify aboneliği ve ödeme planını seçmek",
            "Ödeme sağlayıcısı ve banka doğrulamasını yapmak",
            "Domain satın almak veya bağlamak",
            "Vergi, şirket ve yasal bilgileri doğrulamak",
            "Tema/mağaza yayınını ve canlı ürünleri son kez onaylamak",
        ],
        "safety": "Bu plan canlı temayı, domaini, ödemeyi veya mağaza ayarlarını değiştirmez.",
    }


def create_store_page(*, store_selector: str, title: str, body: str = "", handle: str = "",
                      publish: bool = False, confirmation_phrase: str = "") -> dict[str, Any]:
    """Create an online-store page; keep it unpublished unless explicitly confirmed."""
    title = str(title or "").strip()
    if not title:
        raise ValueError("Sayfa başlığı gerekli.")
    if publish and str(confirmation_phrase).strip() != "ONAYLIYORUM":
        publish = False
        note = "Sayfa güvenlik için taslak olarak bırakıldı; yayınlamak için ONAYLIYORUM gerekir."
    else:
        note = "Sayfa oluşturuldu."
    store = _resolve_store(store_selector)
    mutation = """mutation CreatePage($page: PageCreateInput!) {
      pageCreate(page: $page) {
        page { id title handle isPublished }
        userErrors { field message }
      }
    }"""
    page = {"title": title, "body": str(body or ""), "isPublished": bool(publish)}
    if handle:
        page["handle"] = str(handle).strip()
    data = _graphql(store, mutation, {"page": page})
    result = data.get("pageCreate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify sayfası oluşturulamadı: " + "; ".join(str(e.get("message", "")) for e in errors))
    created = result.get("page") or {}
    return {"status": "created", "page": created, "message": note}


def create_store_collection(*, store_selector: str, title: str, description: str = "", handle: str = "",
                            confirmation_phrase: str = "") -> dict[str, Any]:
    """Create an unpublished manual collection after confirmation."""
    title = str(title or "").strip()
    if not title:
        raise ValueError("Koleksiyon adı gerekli.")
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_created", "message": "Koleksiyon oluşturulmadı. Canlı mağaza değişikliği için ONAYLIYORUM gerekir."}
    store = _resolve_store(store_selector)
    mutation = """mutation CreateCollection($collection: CollectionCreateInput!) {
      collectionCreate(collection: $collection) {
        collection { id title handle }
        userErrors { field message }
      }
    }"""
    collection = {"title": title, "descriptionHtml": str(description or ""), "sortOrder": "MANUAL"}
    if handle:
        collection["handle"] = str(handle).strip()
    data = _graphql(store, mutation, {"collection": collection})
    result = data.get("collectionCreate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify koleksiyonu oluşturulamadı: " + "; ".join(str(e.get("message", "")) for e in errors))
    return {"status": "created", "collection": result.get("collection") or {},
            "message": "Koleksiyon oluşturuldu; Shopify varsayılanı olarak yayınlanmamış olabilir."}


def create_store_menu(*, store_selector: str, title: str, handle: str, items: list[dict[str, Any]],
                      confirmation_phrase: str = "") -> dict[str, Any]:
    """Create a navigation menu after confirmation."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_created", "message": "Menü oluşturulmadı. ONAYLIYORUM gerekir."}
    if not title or not handle or not isinstance(items, list) or not items:
        raise ValueError("Menü adı, handle ve en az bir menü öğesi gerekli.")
    store = _resolve_store(store_selector)
    mutation = """mutation CreateMenu($title: String!, $handle: String!, $items: [MenuItemCreateInput!]!) {
      menuCreate(title: $title, handle: $handle, items: $items) {
        menu { id title handle }
        userErrors { field message }
      }
    }"""
    data = _graphql(store, mutation, {"title": title, "handle": handle, "items": items})
    result = data.get("menuCreate", {})
    errors = result.get("userErrors", [])
    if errors:
        raise RuntimeError("Shopify menüsü oluşturulamadı: " + "; ".join(str(e.get("message", "")) for e in errors))
    return {"status": "created", "menu": result.get("menu") or {}, "message": "Shopify menüsü oluşturuldu."}


def create_bulk_product_drafts(*, store_selector: str, products: list[dict[str, Any]],
                               confirmation_phrase: str = "") -> dict[str, Any]:
    """Create several unpublished product drafts after confirmation."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_created", "count": 0, "message": "Toplu ürün aktarılmadı. ONAYLIYORUM gerekir."}
    if not isinstance(products, list) or not products:
        raise ValueError("En az bir ürün içeren products listesi gerekli.")
    if len(products) > 50:
        raise ValueError("Tek seferde en fazla 50 taslak ürün aktarılabilir.")
    results = []
    for item in products:
        if not isinstance(item, dict):
            continue
        results.append(create_product_draft(
            store_selector=store_selector, title=str(item.get("title", "")),
            description=str(item.get("description", "")), vendor=str(item.get("vendor", "")),
            product_type=str(item.get("product_type", "")), tags=item.get("tags", []),
            price=float(item["price"]) if item.get("price") not in (None, "") else None,
            currency=str(item.get("currency", "TRY")),
        ))
    return {"status": "created", "count": len(results), "products": results,
            "message": "Ürünler Shopify’da taslak olarak oluşturuldu; otomatik yayınlanmadı."}


def _media_urls(value: Any, field_name: str, *, limit: int = 8) -> list[str]:
    """Normalize supplied media links and allow only public HTTPS URLs."""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        raw_items: Any = value
        if value.lstrip().startswith("["):
            try:
                raw_items = json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{field_name} JSON medya listesi geçersiz.") from exc
        elif "\n" in value:
            raw_items = value.splitlines()
        else:
            raw_items = [value]
    else:
        raw_items = value
    if not isinstance(raw_items, (list, tuple)):
        raise ValueError(f"{field_name} bir URL listesi olmalı.")
    urls: list[str] = []
    for item in raw_items:
        url = str(item or "").strip()
        if not url:
            continue
        parsed = urlsplit(url)
        if (len(url) > 2048 or parsed.scheme.lower() != "https" or not parsed.hostname
                or parsed.username or parsed.password or any(ord(char) < 32 for char in url)):
            raise ValueError(f"{field_name} için herkese açık, geçerli HTTPS bağlantısı gerekli.")
        if url not in urls:
            urls.append(url)
    if len(urls) > limit:
        raise ValueError(f"{field_name} için en fazla {limit} medya bağlantısı eklenebilir.")
    return urls


def create_advanced_landing_page(*, store_selector: str, title: str, headline: str,
                                 body: str = "", image_url: str = "", video_url: str = "",
                                 before_image_url: str = "", after_image_url: str = "",
                                 handle: str = "", confirmation_phrase: str = "",
                                 image_urls: Any = None, video_urls: Any = None,
                                 image_alt: str = "", video_poster_url: str = "",
                                 motion_style: str = "soft_zoom") -> dict[str, Any]:
    """Create an unpublished Shopify page with a responsive photo/video showcase."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_created", "message": "Özel sayfa oluşturulmadı. ONAYLIYORUM gerekir."}
    title = str(title or "").strip()
    headline = str(headline or "").strip()
    if not title or not headline:
        raise ValueError("Özel sayfa başlığı ve ana mesajı gerekli.")

    def esc(value: str) -> str:
        import html
        return html.escape(str(value or ""), quote=True)

    images = _media_urls(image_urls, "image_urls")
    videos = _media_urls(video_urls, "video_urls")
    for legacy, target, field_name in ((image_url, images, "image_url"), (video_url, videos, "video_url")):
        if str(legacy or "").strip():
            normalized = _media_urls(str(legacy), field_name, limit=8)
            for url in normalized:
                if url not in target:
                    target.insert(0, url)
    if len(images) > 8 or len(videos) > 8:
        raise ValueError("En fazla 8 fotoğraf ve 8 video eklenebilir.")
    poster_urls = _media_urls(video_poster_url, "video_poster_url", limit=1)
    before_urls = _media_urls(before_image_url, "before_image_url", limit=1)
    after_urls = _media_urls(after_image_url, "after_image_url", limit=1)
    motion_classes = {
        "soft_zoom": "jarvis-motion-soft-zoom",
        "float": "jarvis-motion-float",
        "none": "jarvis-motion-none",
    }
    motion_style = str(motion_style or "soft_zoom").strip().lower()
    if motion_style not in motion_classes:
        raise ValueError("motion_style soft_zoom, float veya none olmalı.")
    motion_class = motion_classes[motion_style]

    image_markup = ""
    if images:
        image_markup = (f'<figure class="jarvis-media-card {motion_class}"><img src="{esc(images[0])}" '
                        f'alt="{esc(image_alt or title)}" loading="eager" fetchpriority="high" decoding="async"></figure>')
    video_markup = ""
    if videos:
        poster = f' poster="{esc(poster_urls[0])}"' if poster_urls else ""
        video_markup = (f'<figure class="jarvis-media-card jarvis-video-card"><video controls playsinline '
                        f'preload="metadata"{poster} aria-label="{esc(title)} ürün videosu">'
                        f'<source src="{esc(videos[0])}"></video></figure>')
    hero_media = f'<div class="jarvis-featured-media">{image_markup}{video_markup}</div>' if image_markup or video_markup else ""

    gallery_cards: list[str] = []
    for index, url in enumerate(images[1:], start=2):
        gallery_cards.append(
            f'<figure class="jarvis-media-card {motion_class}"><img src="{esc(url)}" '
            f'alt="{esc(title)} ürün fotoğrafı {index}" loading="lazy" decoding="async"></figure>')
    for index, url in enumerate(videos[1:], start=2):
        poster = f' poster="{esc(poster_urls[0])}"' if poster_urls else ""
        gallery_cards.append(
            f'<figure class="jarvis-media-card jarvis-video-card"><video controls playsinline '
            f'preload="metadata"{poster} aria-label="{esc(title)} ürün videosu {index}">'
            f'<source src="{esc(url)}"></video></figure>')
    gallery = (f'<section class="jarvis-gallery" aria-label="Ürün fotoğraf ve videoları">'
               f'<div class="jarvis-gallery-grid">{"".join(gallery_cards)}</div></section>') if gallery_cards else ""

    compare = ""
    if before_urls and after_urls:
        compare = (f'<section class="jarvis-compare"><h2>Önce / Sonra</h2>'
                   f'<div class="jarvis-compare-grid"><figure><img src="{esc(before_urls[0])}" alt="Önce" loading="lazy"><figcaption>Önce</figcaption></figure>'
                   f'<figure><img src="{esc(after_urls[0])}" alt="Sonra" loading="lazy"><figcaption>Sonra</figcaption></figure></div></section>')
    body_html = f'''<style>
.jarvis-page{{--jarvis-ink:#12202b;--jarvis-accent:#0d7f78;max-width:1180px;margin:auto;color:var(--jarvis-ink);font-family:inherit;overflow:hidden}}
.jarvis-hero{{position:relative;padding:clamp(2.5rem,7vw,6.5rem) clamp(1rem,4vw,3.5rem);text-align:center;background:radial-gradient(ellipse at 15% 0%,#d7f5ef 0,transparent 48%),linear-gradient(135deg,#f8fbfc,#edf4f7);border-radius:0 0 30px 30px;animation:jarvis-in .75s cubic-bezier(.2,.8,.2,1) both}}
.jarvis-hero-copy{{max-width:760px;margin:0 auto 2rem}}
.jarvis-eyebrow{{color:var(--jarvis-accent);font-size:.82rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase}}
.jarvis-hero h1{{font-size:clamp(2rem,6vw,4.5rem);line-height:1.04;letter-spacing:-.035em;margin:.35em 0}}
.jarvis-hero-copy p{{font-size:clamp(1rem,2vw,1.2rem);line-height:1.75}}
.jarvis-featured-media{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:clamp(.8rem,2vw,1.4rem);max-width:1040px;margin:2rem auto 0}}
.jarvis-media-card{{position:relative;isolation:isolate;margin:0;overflow:hidden;aspect-ratio:4/3;border-radius:22px;background:#dce8eb;box-shadow:0 20px 55px #173e4a20;transform:translateZ(0)}}
.jarvis-media-card::after{{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(145deg,#fff2,transparent 42%,#07151a14)}}
.jarvis-media-card img,.jarvis-media-card video{{display:block;width:100%;height:100%;object-fit:cover;border-radius:inherit}}
.jarvis-media-card img{{transition:transform .7s cubic-bezier(.2,.8,.2,1),filter .7s ease}}
.jarvis-media-card:hover img{{transform:scale(1.045);filter:saturate(1.06)}}
.jarvis-motion-soft-zoom img{{animation:jarvis-soft-zoom 16s ease-in-out infinite alternate}}
.jarvis-motion-float{{animation:jarvis-float 7s ease-in-out infinite}}
.jarvis-motion-none img{{animation:none}}
.jarvis-gallery{{padding:clamp(2rem,5vw,4rem) clamp(1rem,3vw,2rem)}}
.jarvis-gallery-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr));gap:clamp(.75rem,2vw,1.25rem)}}
.jarvis-compare{{padding:2rem 1rem;text-align:center}}
.jarvis-compare h2{{font-size:clamp(1.5rem,3vw,2.3rem)}}
.jarvis-compare-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;max-width:950px;margin:auto}}
.jarvis-compare-grid figure{{margin:0;overflow:hidden;border-radius:18px;background:#f4f7f8;box-shadow:0 12px 34px #173e4a18}}
.jarvis-compare-grid img{{width:100%;aspect-ratio:4/3;object-fit:cover;display:block}}
.jarvis-compare-grid figcaption{{padding:.8rem;font-weight:650}}
@keyframes jarvis-in{{from{{opacity:0;transform:translateY(18px)}}to{{opacity:1;transform:none}}}}
@keyframes jarvis-soft-zoom{{from{{transform:scale(1)}}to{{transform:scale(1.07)}}}}
@keyframes jarvis-float{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-8px)}}}}
@media(max-width:640px){{.jarvis-compare-grid{{grid-template-columns:1fr}}.jarvis-media-card{{border-radius:16px}}}}
@media(prefers-reduced-motion:reduce){{.jarvis-hero,.jarvis-media-card,.jarvis-media-card img{{animation:none!important;transition:none!important}}}}
</style><main class="jarvis-page"><section class="jarvis-hero"><div class="jarvis-hero-copy"><p class="jarvis-eyebrow">{esc(headline)}</p><h1>{esc(title)}</h1><p>{esc(body)}</p></div>{hero_media}</section>{gallery}{compare}</main>'''
    result = create_store_page(store_selector=store_selector, title=title, body=body_html,
                                handle=handle, publish=False, confirmation_phrase=confirmation_phrase)
    result["design"] = ["responsive medya vitrini", "çoklu fotoğraf/video", f"{motion_style} hareket efekti",
                        "mobil uyumlu oynatıcı", "hareket azaltma erişilebilirlik desteği", "önce/sonra alanı"]
    result["message"] = "İleri seviye fotoğraf/video vitrini Shopify'da taslak sayfa olarak oluşturuldu; otomatik yayınlanmadı. Medyalar HTTPS bağlantılarıyla eklendi."
    return result


def list_themes(store_selector: str) -> list[dict[str, Any]]:
    """List store themes without exposing credentials or changing the storefront."""
    store = _resolve_store(store_selector)
    query = """query JarwisThemeList {
      themes(first: 50) { nodes { id name role processing processingFailed } }
    }"""
    nodes = _graphql(store, query).get("themes", {}).get("nodes", [])
    return [{"id": item.get("id"), "name": item.get("name"), "role": item.get("role"),
             "processing": item.get("processing"), "processing_failed": item.get("processingFailed")}
            for item in nodes]


def _jarwis_theme_section() -> str:
    """Return an editable Online Store 2.0 section for a draft theme homepage."""
    return r'''{% style %}
.jarwis-home-{{ section.id }}{--jarwis-ink:#16212b;--jarwis-accent:#0d7f78;color:var(--jarwis-ink);overflow:hidden}
.jarwis-home-{{ section.id }} .jarwis-wrap{max-width:1240px;margin:auto;padding:clamp(2rem,6vw,6rem) clamp(1rem,4vw,3rem)}
.jarwis-home-{{ section.id }} .jarwis-hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.05fr);gap:clamp(2rem,5vw,5rem);align-items:center;border-radius:30px;background:radial-gradient(ellipse at 10% 0%,#d7f5ef 0,transparent 48%),linear-gradient(135deg,#f8fbfc,#edf4f7)}
.jarwis-home-{{ section.id }} .jarwis-copy{max-width:600px}
.jarwis-home-{{ section.id }} .jarwis-eyebrow{color:var(--jarwis-accent);font-size:.82rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase}
.jarwis-home-{{ section.id }} h1{font-size:clamp(2.3rem,6vw,5.2rem);line-height:1.02;letter-spacing:-.04em;margin:.35em 0}
.jarwis-home-{{ section.id }} .jarwis-description{font-size:clamp(1rem,1.5vw,1.2rem);line-height:1.75;opacity:.84}
.jarwis-home-{{ section.id }} .jarwis-cta{display:inline-flex;margin-top:1rem;padding:.95rem 1.35rem;border-radius:999px;background:var(--jarwis-accent);color:#fff;text-decoration:none;font-weight:700;transition:transform .2s ease,box-shadow .2s ease;box-shadow:0 10px 24px #0d7f7830}
.jarwis-home-{{ section.id }} .jarwis-cta:hover{transform:translateY(-2px);box-shadow:0 14px 30px #0d7f7840}
.jarwis-home-{{ section.id }} .jarwis-media-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(.65rem,1.5vw,1rem)}
.jarwis-home-{{ section.id }} .jarwis-card{position:relative;overflow:hidden;aspect-ratio:4/3;margin:0;border-radius:22px;background:#dce8eb;box-shadow:0 20px 55px #173e4a20;transform:translateZ(0)}
.jarwis-home-{{ section.id }} .jarwis-card img,.jarwis-home-{{ section.id }} .jarwis-card video{display:block;width:100%;height:100%;object-fit:cover;border-radius:inherit}
.jarwis-home-{{ section.id }} .jarwis-card img{transition:transform .7s cubic-bezier(.2,.8,.2,1),filter .7s ease}
.jarwis-home-{{ section.id }} .jarwis-card:hover img{transform:scale(1.045);filter:saturate(1.06)}
.jarwis-home-{{ section.id }} .jarwis-motion-soft_zoom img{animation:jarwis-zoom-{{ section.id }} 16s ease-in-out infinite alternate}
.jarwis-home-{{ section.id }} .jarwis-motion-float{animation:jarwis-float-{{ section.id }} 7s ease-in-out infinite}
@keyframes jarwis-zoom-{{ section.id }}{from{transform:scale(1)}to{transform:scale(1.07)}}
@keyframes jarwis-float-{{ section.id }}{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@media(max-width:760px){.jarwis-home-{{ section.id }} .jarwis-hero{grid-template-columns:1fr;border-radius:20px}.jarwis-home-{{ section.id }} .jarwis-copy{max-width:none}.jarwis-home-{{ section.id }} .jarwis-wrap{padding:2rem 1rem}}
@media(prefers-reduced-motion:reduce){.jarwis-home-{{ section.id }} .jarwis-card,.jarwis-home-{{ section.id }} .jarwis-card img,.jarwis-home-{{ section.id }} .jarwis-cta{animation:none!important;transition:none!important}}
{% endstyle %}
<section class="jarwis-home-{{ section.id }}">
  <div class="jarwis-wrap jarwis-hero">
    <div class="jarwis-copy">
      {% if section.settings.eyebrow != blank %}<p class="jarwis-eyebrow">{{ section.settings.eyebrow | escape }}</p>{% endif %}
      <h1>{{ section.settings.heading | escape }}</h1>
      {% if section.settings.body != blank %}<div class="jarwis-description">{{ section.settings.body | escape | newline_to_br }}</div>{% endif %}
      {% if section.settings.button_label != blank and section.settings.button_url != blank %}<a class="jarwis-cta" href="{{ section.settings.button_url | escape }}">{{ section.settings.button_label | escape }}</a>{% endif %}
    </div>
    {% if section.blocks.size > 0 %}
      <div class="jarwis-media-grid">
        {% for block in section.blocks %}
          <figure class="jarwis-card jarwis-motion-{{ section.settings.motion_style }}" {{ block.shopify_attributes }}>
            {% case block.type %}
              {% when 'image' %}
                {% if block.settings.image_url != blank %}<img src="{{ block.settings.image_url | escape }}" alt="{{ block.settings.alt | default: section.settings.heading | escape }}" loading="lazy" decoding="async">{% endif %}
              {% when 'video' %}
                {% if block.settings.video_url != blank %}<video controls playsinline preload="metadata" aria-label="{{ block.settings.alt | default: section.settings.heading | escape }}"><source src="{{ block.settings.video_url | escape }}"></video>{% endif %}
            {% endcase %}
          </figure>
        {% endfor %}
      </div>
    {% endif %}
  </div>
</section>
{% schema %}
{
  "name": "Jarwis Premium Hero",
  "settings": [
    {"type":"text","id":"eyebrow","label":"Üst kısa mesaj","default":"Yeni sezon"},
    {"type":"text","id":"heading","label":"Başlık","default":"Markanızın öne çıkan ürünü"},
    {"type":"textarea","id":"body","label":"Açıklama","default":"Ürününüzü ve müşteriye sunduğu faydayı kısaca anlatın."},
    {"type":"text","id":"button_label","label":"Buton metni","default":"Ürünleri keşfet"},
    {"type":"url","id":"button_url","label":"Buton bağlantısı"},
    {"type":"select","id":"motion_style","label":"Fotoğraf hareketi","default":"soft_zoom","options":[{"value":"soft_zoom","label":"Yumuşak yakınlaşma"},{"value":"float","label":"Hafif yüzme"},{"value":"none","label":"Kapalı"}]}
  ],
  "blocks": [
    {"type":"image","name":"Fotoğraf","settings":[{"type":"url","id":"image_url","label":"HTTPS fotoğraf bağlantısı"},{"type":"text","id":"alt","label":"Fotoğraf açıklaması","default":"Ürün fotoğrafı"}]},
    {"type":"video","name":"Video","settings":[{"type":"url","id":"video_url","label":"HTTPS MP4/WebM bağlantısı"},{"type":"text","id":"alt","label":"Video açıklaması","default":"Ürün videosu"}]}
  ],
  "max_blocks": 16,
  "presets": [{"name":"Jarwis Premium Hero"}]
}
{% endschema %}'''


def create_unpublished_theme(*, store_selector: str, title: str, headline: str,
                             body: str = "", eyebrow: str = "", button_label: str = "",
                             button_url: str = "", image_urls: Any = None, video_urls: Any = None,
                             image_alt: str = "", source_theme_id: str = "",
                             motion_style: str = "soft_zoom", confirmation_phrase: str = "") -> dict[str, Any]:
    """Duplicate the live theme, then add the Jarwis homepage section to the unpublished copy."""
    if str(confirmation_phrase).strip() != "ONAYLIYORUM":
        return {"status": "not_created", "message": "Tema kopyalanmadı. Taslak tema oluşturmak için tam ONAYLIYORUM gerekir."}
    title = str(title or "").strip()
    headline = str(headline or "").strip()
    if not title or not headline:
        raise ValueError("Mağaza/ürün adı ve ana sayfa başlığı gerekli.")
    images = _media_urls(image_urls, "image_urls")
    videos = _media_urls(video_urls, "video_urls")
    motion_style = str(motion_style or "soft_zoom").strip().lower()
    if motion_style not in {"soft_zoom", "float", "none"}:
        raise ValueError("motion_style soft_zoom, float veya none olmalı.")
    if button_url:
        button_url = str(button_url).strip()
        if button_url.startswith("/") and not button_url.startswith("//"):
            pass
        else:
            parsed_button = urlsplit(button_url)
            if parsed_button.scheme.lower() != "https" or not parsed_button.hostname or parsed_button.username or parsed_button.password:
                raise ValueError("Buton bağlantısı mağaza içi /yol veya geçerli HTTPS URL'si olmalı.")

    store = _resolve_store(store_selector)
    try:
        themes = list_themes(store_selector)
    except RuntimeError as exc:
        return {"status": "theme_read_blocked", "message": f"Shopify temaları okunamadı. read_themes iznini ve mağaza erişimini kontrol et. Ayrıntı: {str(exc)[:240]}"}
    source = next((item for item in themes if item.get("id") == source_theme_id), None) if source_theme_id else next(
        (item for item in themes if item.get("role") == "MAIN"), None)
    if not source:
        raise ValueError("Kaynak tema bulunamadı. MAIN rolündeki temayı veya listelenen bir theme_id değerini seç.")
    if source.get("role") not in {"MAIN", "UNPUBLISHED"}:
        raise ValueError("Yalnızca MAIN veya UNPUBLISHED rolündeki tema kopyalanabilir.")
    if source.get("processing") or source.get("processing_failed"):
        return {"status": "theme_not_ready", "message": "Kaynak tema şu anda işleniyor veya Shopify işlem hatası bildirdi; Jarwis kopya oluşturmadı."}
    template_query = """query JarwisThemeTemplateCheck($id: ID!) {
      theme(id: $id) {
        files(filenames: [\"templates/index.json\"], first: 1) {
          nodes { filename body { ... on OnlineStoreThemeFileBodyText { content } } }
        }
      }
    }"""
    try:
        theme_meta = _graphql(store, template_query, {"id": source["id"]}).get("theme") or {}
    except RuntimeError as exc:
        return {"status": "theme_read_blocked", "message": f"Kaynak temanın yapısı kontrol edilemedi; Jarwis kopya oluşturmadı. read_themes iznini doğrula. Ayrıntı: {str(exc)[:240]}"}
    index_files = ((theme_meta.get("files") or {}).get("nodes") or [])
    index_file = next((item for item in index_files if item.get("filename") == "templates/index.json"), None)
    if not index_file:
        return {"status": "unsupported_theme_structure", "message": "Kaynak tema Online Store 2.0 templates/index.json ana sayfa şablonunu içermiyor. Jarwis uyumsuz temayı değiştirmedi veya kopyalamadı."}
    template_content = ((index_file.get("body") or {}).get("content") or "").strip()
    try:
        homepage_template = json.loads(template_content)
    except json.JSONDecodeError:
        return {"status": "unsupported_theme_structure", "message": "Kaynak temanın ana sayfa JSON şablonu okunamadı; Jarwis kopya oluşturmadı ve mevcut bölümleri riske atmadı."}
    if not isinstance(homepage_template, dict) or not isinstance(homepage_template.get("sections"), dict) \
            or not isinstance(homepage_template.get("order"), list):
        return {"status": "unsupported_theme_structure", "message": "Kaynak ana sayfa şablonunun yapısı desteklenmiyor; Jarwis kopya oluşturmadı."}
    section_key = "jarwis_home_hero"
    suffix = 2
    while section_key in homepage_template["sections"]:
        section_key = f"jarwis_home_hero_{suffix}"
        suffix += 1

    theme_name = f"Jarwis - {title}"[:80]
    duplicate_mutation = """mutation JarwisThemeDuplicate($id: ID!, $name: String!) {
      themeDuplicate(id: $id, name: $name) {
        newTheme { id name role }
        userErrors { field message }
      }
    }"""
    try:
        duplicate_data = _graphql(store, duplicate_mutation, {"id": source["id"], "name": theme_name})
    except RuntimeError as exc:
        text = str(exc)
        if "access denied" in text.lower() or "write_themes" in text.lower() or "exemption" in text.lower():
            return {"status": "theme_write_blocked", "message": "Shopify tema kopyalama isteğini reddetti. read_themes/write_themes kapsamı tek başına yetmeyebilir; Shopify themeDuplicate için ayrıca Shopify istisnası/onayı isteyebilir. Canlı tema değiştirilmedi."}
        raise
    duplicate = duplicate_data.get("themeDuplicate", {})
    duplicate_errors = duplicate.get("userErrors", [])
    if duplicate_errors:
        messages = "; ".join(str(item.get("message", "")) for item in duplicate_errors)
        if any(word in messages.lower() for word in ("access", "write_themes", "exemption", "permission")):
            return {"status": "theme_write_blocked", "message": "Shopify tema kopyalama yetkisini reddetti; write_themes için ayrıca Shopify istisnası gerekebilir. Canlı tema değiştirilmedi."}
        raise RuntimeError("Shopify tema kopyası oluşturulamadı: " + messages)
    new_theme = duplicate.get("newTheme") or {}
    theme_id = str(new_theme.get("id") or "")
    if not theme_id:
        raise RuntimeError("Shopify tema kopyası oluşturuldu yanıtında theme ID yok.")
    if new_theme.get("role") != "UNPUBLISHED":
        return {"status": "unexpected_theme_role", "theme": new_theme,
                "message": "Kopyanın UNPUBLISHED olduğu doğrulanamadı; Jarwis tema dosyalarını yazmadı. Canlı temada değişiklik yapılmadı."}

    settings = {
        "eyebrow": str(eyebrow or "Yeni sezon")[:100],
        "heading": headline[:160],
        "body": str(body or "")[:2000],
        "button_label": str(button_label or "Ürünleri keşfet")[:60],
        "button_url": button_url,
        "motion_style": motion_style,
    }
    blocks: dict[str, Any] = {}
    block_order: list[str] = []
    for index, url in enumerate(images, start=1):
        key = f"image_{index}"
        blocks[key] = {"type": "image", "settings": {
            "image_url": url, "alt": str(image_alt or f"{title} ürün fotoğrafı {index}")[:250]}}
        block_order.append(key)
    for index, url in enumerate(videos, start=1):
        key = f"video_{index}"
        blocks[key] = {"type": "video", "settings": {
            "video_url": url, "alt": f"{title} ürün videosu {index}"[:250]}}
        block_order.append(key)
    homepage_template["sections"][section_key] = {"type": "jarwis-home-showcase", "settings": settings,
                                                   "blocks": blocks, "block_order": block_order}
    homepage_template["order"].insert(0, section_key)
    template_value = json.dumps(homepage_template, ensure_ascii=False, separators=(",", ":"))
    files = [
        {"filename": "sections/jarwis-home-showcase.liquid", "body": {"type": "TEXT", "value": _jarwis_theme_section()}},
        {"filename": "templates/index.json", "body": {"type": "TEXT", "value": template_value}},
    ]
    files_mutation = """mutation JarwisThemeFilesUpsert($themeId: ID!, $files: [OnlineStoreThemeFilesUpsertFileInput!]!) {
      themeFilesUpsert(themeId: $themeId, files: $files) {
        upsertedThemeFiles { filename }
        job { id }
        userErrors { field message }
      }
    }"""
    try:
        files_data = _graphql(store, files_mutation, {"themeId": theme_id, "files": files})
    except RuntimeError as exc:
        text = str(exc)
        if "access denied" in text.lower() or "write_themes" in text.lower() or "exemption" in text.lower():
            return {"status": "theme_files_blocked", "theme": new_theme,
                    "message": "Tema kopyası UNPUBLISHED olarak oluşturuldu fakat Shopify tema dosyası yazımını reddetti. write_themes kapsamına ek olarak Shopify istisnası gerekebilir. Canlı tema değiştirilmedi; kopya yayımlanmamış olarak kaldı."}
        raise
    result = files_data.get("themeFilesUpsert", {})
    errors = result.get("userErrors", [])
    if errors:
        messages = "; ".join(str(item.get("message", "")) for item in errors)
        if any(word in messages.lower() for word in ("access", "write_themes", "exemption", "permission")):
            return {"status": "theme_files_blocked", "theme": new_theme,
                    "message": "Shopify tema kopyası oluşturuldu ancak dosya yazım yetkisi reddedildi; ayrı Shopify theme API istisnası gerekebilir. Kopya yayımlanmamış durumda."}
        return {"status": "theme_files_failed", "theme": new_theme, "errors": errors,
                "message": "Tema kopyası oluşturuldu ancak Shopify ana sayfa dosyalarını uygulayamadı; canlı tema değişmedi."}

    numeric_id = theme_id.rsplit("/", 1)[-1]
    job_id = (result.get("job") or {}).get("id")
    return {"status": "theme_update_processing" if job_id else "unpublished_theme_ready", "theme": new_theme,
            "source_theme": {"id": source.get("id"), "name": source.get("name"), "role": source.get("role")},
            "upserted_files": [item.get("filename") for item in result.get("upsertedThemeFiles", [])],
            "job_id": job_id,
            "preview_url": f"https://{store['domain']}/admin/themes/{numeric_id}/editor",
            "message": ("Shopify tema dosyalarını arka planda işliyor. İş tamamlandıktan sonra aşağıdaki önizlemeyi aç; tema yayımlanmamış kopyadır ve canlı temaya dokunulmadı."
                        if job_id else "Jarwis ana sayfa vitrini mevcut temanın yayımlanmamış kopyasına eklendi. Canlı temaya dokunulmadı; önizleyip Shopify'da ayrıca yayımlayabilirsin.")}


def run_shopify_manager(args: dict[str, Any]) -> str:
    action = str(args.get("action", "stores") or "stores").lower()
    if action == "stores":
        stores = configured_stores()
        return json.dumps(stores, ensure_ascii=False, indent=2) if stores else f"Shopify mağazası bağlı değil. Yerel ayar dosyası: {config_path()}"
    if action == "check":
        return json.dumps(check_store(str(args.get("store", ""))), ensure_ascii=False, indent=2)
    if action == "list_products":
        return json.dumps(list_products(str(args.get("store", "")), args.get("limit", 10)), ensure_ascii=False, indent=2)
    if action in {"inventory", "list_inventory", "stock"}:
        return json.dumps(inventory_report(str(args.get("store", "")), args.get("limit", 50)), ensure_ascii=False, indent=2)
    if action in {"update_inventory", "set_inventory", "update_stock"}:
        return json.dumps(update_inventory(
            store_selector=str(args.get("store", "")), inventory_item_id=str(args.get("inventory_item_id", "")),
            location_id=str(args.get("location_id", "")), quantity=int(args.get("quantity", 0)),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"update_price", "set_price"}:
        return json.dumps(update_variant_price(
            store_selector=str(args.get("store", "")), product_id=str(args.get("product_id", "")),
            variant_id=str(args.get("variant_id", "")), price=float(args.get("price", 0)),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"orders", "list_orders"}:
        return json.dumps(list_orders(str(args.get("store", "")), args.get("limit", 20)), ensure_ascii=False, indent=2)
    if action in {"daily_report", "store_report"}:
        return json.dumps(shopify_daily_report(str(args.get("store", ""))), ensure_ascii=False, indent=2)
    if action == "analyze_store":
        return json.dumps(analyze_shopify_store(str(args.get("store", ""))), ensure_ascii=False, indent=2)
    if action in {"setup_plan", "store_setup", "launch_plan"}:
        return json.dumps(store_setup_plan(
            store_selector=str(args.get("store", "")), brand_name=str(args.get("brand_name", "")),
            niche=str(args.get("niche", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"create_page", "create_store_page"}:
        return json.dumps(create_store_page(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            body=str(args.get("body", "")), handle=str(args.get("handle", "")),
            publish=bool(args.get("publish", False)), confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"create_collection", "create_store_collection"}:
        return json.dumps(create_store_collection(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            description=str(args.get("description", "")), handle=str(args.get("handle", "")),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"create_menu", "create_store_menu"}:
        items = args.get("items", [])
        if isinstance(items, str):
            items = json.loads(items)
        return json.dumps(create_store_menu(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            handle=str(args.get("handle", "")), items=items,
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"bulk_products", "bulk_product_drafts"}:
        products = args.get("products", [])
        if isinstance(products, str):
            products = json.loads(products)
        return json.dumps(create_bulk_product_drafts(
            store_selector=str(args.get("store", "")), products=products,
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"advanced_page", "advanced_landing_page", "custom_page"}:
        return json.dumps(create_advanced_landing_page(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            headline=str(args.get("headline", "")), body=str(args.get("body", "")),
            image_url=str(args.get("image_url", "")), video_url=str(args.get("video_url", "")),
            before_image_url=str(args.get("before_image_url", "")), after_image_url=str(args.get("after_image_url", "")),
            handle=str(args.get("handle", "")), confirmation_phrase=str(args.get("confirmation_phrase", "")),
            image_urls=args.get("image_urls"), video_urls=args.get("video_urls"),
            image_alt=str(args.get("image_alt", "")), video_poster_url=str(args.get("video_poster_url", "")),
            motion_style=str(args.get("motion_style", "soft_zoom")),
        ), ensure_ascii=False, indent=2)
    if action == "create_draft":
        tags = args.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        price = float(args["price"]) if args.get("price") not in (None, "") else None
        return json.dumps(create_product_draft(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            description=str(args.get("description", "")), vendor=str(args.get("vendor", "")),
            product_type=str(args.get("product_type", "")), tags=tags, price=price,
            currency=str(args.get("currency", "TRY")), image_urls=args.get("image_urls"),
            video_urls=args.get("video_urls"),
        ), ensure_ascii=False, indent=2)
    if action in {"publish_product", "activate_product"}:
        return json.dumps(publish_product(
            store_selector=str(args.get("store", "")),
            product_id=str(args.get("product_id", "")),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action in {"themes", "list_themes"}:
        return json.dumps(list_themes(str(args.get("store", ""))), ensure_ascii=False, indent=2)
    if action in {"theme_draft", "create_theme_draft"}:
        return json.dumps(create_unpublished_theme(
            store_selector=str(args.get("store", "")), title=str(args.get("title", "")),
            headline=str(args.get("headline", "")), body=str(args.get("body", "")),
            eyebrow=str(args.get("eyebrow", "")), button_label=str(args.get("button_label", "")),
            button_url=str(args.get("button_url", "")), image_urls=args.get("image_urls"),
            video_urls=args.get("video_urls"), image_alt=str(args.get("image_alt", "")),
            source_theme_id=str(args.get("source_theme_id", "")),
            motion_style=str(args.get("motion_style", "soft_zoom")),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
        ), ensure_ascii=False, indent=2)
    if action == "theme_brief":
        niche = str(args.get("product_type", "")).strip() or "belirtilmemiş niş"
        title = str(args.get("title", "")).strip() or "Marka bilgisi bekleniyor"
        return (f"{niche} için Shopify tema tasarım taslağı: marka='{title}'. Öneri: üst bildirim çubuğu, ürün kategorileri, "
                "tek güçlü hero mesajı, en çok satanlar, fayda/kanıt blokları, SSS ve teslimat/iade açıklaması. "
                "Bu yalnızca yerel taslaktır; mağaza açmaz, ücretli tema satın almaz ve canlı temayı değiştirmez. "
                "Gerçek tema düzenlemesi Shopify mağaza sahibi izni ve write_themes yetkisi gerektirir.")
    return "Shopify action stores/check/list_products/inventory/update_inventory/update_price/orders/daily_report/analyze_store/setup_plan/create_page/create_collection/create_menu/bulk_products/advanced_page/create_draft/publish_product/themes/theme_draft/theme_brief olmalı. analyze_store yalnızca okur; theme_draft ve yayınlama için ONAYLIYORUM gerekir."
