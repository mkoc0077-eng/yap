"""Consent-aware local CRM, public opportunity research and bounded Gmail outreach."""
from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import urlsplit

from actions import growth_store
from actions.business_integrations import integration_status, config_path
from actions.gmail_client import create_draft, read_message, resolve_gmail_account, search_messages, send_message
from actions.project_opportunities import research_project_opportunities


def create_lead(*, organization: str = "", name: str = "", email: str = "", platform: str = "",
                profile_url: str = "", source: str = "manual", stage: str = "new", notes: str = "") -> dict[str, Any]:
    if email and ("@" not in email or len(email) > 254):
        raise ValueError("E-posta biçimi geçerli görünmüyor.")
    lead_id = growth_store.save_lead({"organization": organization, "name": name, "email": email,
                                      "platform": platform, "profile_url": profile_url,
                                      "source": source, "stage": stage, "notes": notes})
    return {"lead_id": lead_id, "stage": stage, "message": "Kayıt yalnızca bu bilgisayardaki yerel CRM veritabanına eklendi."}


def draft_outreach(*, recipient: str, organization: str = "", product: str = "", goal: str = "partnership") -> dict[str, str]:
    recipient = str(recipient or "").strip() or "Merhaba"
    organization = str(organization or "").strip()
    product = str(product or "ürün/hizmetimiz").strip()
    subject = f"{product} için {goal} iş birliği"
    greeting = f"Merhaba {recipient},"
    body = (f"{greeting}\n\n{organization + ' ekibiyle ' if organization else ''}{product} hakkında kısa bir iş birliği önerisi paylaşmak istiyorum. "
            "Uygunsa, hedef ve karşılıklı beklentileri konuşmak için kısa bir görüşme planlayabiliriz.\n\n"
            "Herhangi bir taahhüt veya kesin koşul içermeyen ilk taslaktır. Göndermeden önce içeriği ve alıcıyı gözden geçir.\n\n"
            "İyi günler")
    return {"subject": subject, "body": body,
            "note": "Taslak hazırlandı; Gmail gönderimi için ayrıca açık ONAYLIYORUM gerekir."}


def rank_partners(limit: int = 20) -> list[dict[str, Any]]:
    """Rank user-provided/officially imported leads; never scrape people."""
    rows = growth_store.list_leads(limit=limit)
    scored = []
    for row in rows:
        score = 0
        if row.get("organization"): score += 25
        if row.get("email"): score += 25
        if row.get("profile_url"): score += 20
        if row.get("platform"): score += 15
        if row.get("notes"): score += 15
        item = dict(row)
        item["partner_score"] = score
        item["recommendation"] = "öncelikli incele" if score >= 70 else "bilgi tamamla"
        scored.append(item)
    return sorted(scored, key=lambda item: (-item["partner_score"], item.get("updated_at", "")))


def _parse_campaign_recipients(value: Any) -> list[dict[str, str]]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            raise ValueError("recipients_json geçerli JSON listesi olmalı.") from None
    if not isinstance(value, list) or not value:
        raise ValueError("Kampanya için en az bir alıcı gerekir.")
    if len(value) > 5:
        raise ValueError("Tek onaylı kampanyada en fazla 5 alıcı gönderilebilir.")
    recipients: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Her alıcı kurum, e-posta ve kaynak bilgisi içermeli.")
        email = str(item.get("email", "")).strip().lower()
        organization = str(item.get("organization", "")).strip()
        name = str(item.get("name", "")).strip()
        source_url = str(item.get("source_url", "")).strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
            raise ValueError("Her kampanya alıcısı için geçerli iş e-posta adresi gerekli.")
        if email in seen:
            continue
        if not organization:
            raise ValueError("Her alıcı için kurum adı gerekli.")
        if source_url != "user-provided":
            parsed = urlsplit(source_url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Her e-posta için resmi HTTPS kaynak URL'si gerekli; kullanıcı verdiği adreslerde source_url='user-provided' kullan.")
        seen.add(email)
        recipients.append({"email": email, "organization": organization[:200],
                           "name": name[:120], "source_url": source_url[:2048]})
    if not recipients:
        raise ValueError("Kampanyada yinelenmeyen alıcı bulunamadı.")
    return recipients


def _campaign_messages(payload: dict[str, Any]) -> list[dict[str, str]]:
    subject = str(payload.get("subject", "")).strip()
    body = str(payload.get("body", "")).strip()
    messages = []
    for recipient in payload.get("recipients", []):
        replacements = {"{organization}": recipient["organization"],
                        "{name}": recipient.get("name") or "ekip"}
        final_subject, final_body = subject, body
        for marker, value in replacements.items():
            final_subject = final_subject.replace(marker, value)
            final_body = final_body.replace(marker, value)
        messages.append({"to": recipient["email"], "organization": recipient["organization"],
                         "source_url": recipient["source_url"], "subject": final_subject,
                         "body": final_body})
    return messages


def gmail_campaign(*, recipients_json: Any, subject: str, body: str, gmail_account: str = "",
                   project_id: str = "", proposal_id: str = "",
                   confirmation_phrase: str = "") -> dict[str, Any]:
    """Prepare exact bounded email batch; one confirmation approves only this campaign."""
    if not proposal_id:
        recipients = _parse_campaign_recipients(recipients_json)
        subject, body = str(subject or "").strip(), str(body or "").strip()
        if not subject or not body:
            raise ValueError("E-posta kampanyası için konu ve mesaj metni gerekli.")
        if len(subject) > 200 or len(body) > 5000:
            raise ValueError("Konu en fazla 200, mesaj metni en fazla 5.000 karakter olabilir.")
        account = resolve_gmail_account(gmail_account)
        payload = {"recipients": recipients, "subject": subject, "body": body,
                   "gmail_account": account["email"], "project_id": str(project_id or "")[:80]}
        messages = _campaign_messages(payload)
        proposal_preview = {
            "Gmail hesabı": account["email"],
            "Alıcı sayısı": len(messages),
            "Alıcılar ve gönderilecek tam içerik": messages,
            "CRM": "Başarılı gönderimler yerel CRM'de contacted olarak kaydedilir.",
            "Sınırlar": "Bu tek kampanya en fazla 5 resmi/sağlanan iş adresine gönderilir; otomatik takip, pazarlık veya anlaşma kabulü yapılmaz.",
        }
        pending_id = growth_store.create_proposal(
            "gmail_campaign", payload, json.dumps(proposal_preview, ensure_ascii=False), ttl_minutes=20)
        return {"status": "confirmation_required", "proposal_id": pending_id,
                "expires_in_minutes": 20, "preview": proposal_preview,
                "message": "Henüz e-posta gönderilmedi. Yukarıdaki bütün alıcıları ve her tam mesajı göster; bu kampanyanın tamamını onaylarsa kullanıcıdan ONAYLIYORUM iste."}

    pending = growth_store.get_proposal(proposal_id)
    if not pending or pending.get("action_type") != "gmail_campaign":
        return {"status": "proposal_not_found", "message": "Bu Gmail kampanya önizlemesi bulunamadı veya süresi doldu; gönderim yapılmadı."}
    if pending.get("status") != "pending":
        return {"status": "not_sent", "proposal_status": pending.get("status"),
                "message": "Bu kampanya artık beklemede değil; tekrar gönderim yapılmadı."}
    if str(confirmation_phrase or "").strip() != "ONAYLIYORUM":
        return {"status": "confirmation_required", "proposal_id": proposal_id,
                "preview": json.loads(pending["preview"]), "message": "Gönderim yapılmadı. Yalnız kampanya önizlemesinin tamamından sonra ONAYLIYORUM kabul edilir."}

    payload = pending["payload"]
    if not growth_store.claim_proposal(proposal_id):
        return {"status": "not_sent", "message": "Kampanya zaten başlatıldı, tamamlandı veya süresi doldu; yinelenen gönderim önlendi."}
    results: list[dict[str, Any]] = []
    for index, message in enumerate(_campaign_messages(payload)):
        if index:
            time.sleep(1)
        try:
            sent = send_message(to=message["to"], subject=message["subject"], body=message["body"],
                                confirmation_phrase="ONAYLIYORUM", account_email=payload["gmail_account"])
            if sent.get("status") != "sent":
                raise RuntimeError(str(sent.get("message", "Gmail gönderimi tamamlanmadı.")))
        except Exception as exc:
            results.append({"email": message["to"], "organization": message["organization"],
                            "status": "failed", "error": type(exc).__name__})
            continue
        lead_id = ""
        crm_status = "saved"
        try:
            lead_id = growth_store.save_lead({
                "organization": message["organization"], "name": next(
                    (item.get("name", "") for item in payload["recipients"] if item["email"] == message["to"]), ""),
                "email": message["to"], "platform": "email", "profile_url": message["source_url"],
                "source": "gmail_campaign", "stage": "contacted",
                "notes": f"Kampanya {proposal_id}; proje {payload.get('project_id') or 'belirtilmedi'}; e-posta gönderildi.",
            })
        except Exception as exc:
            crm_status = f"failed:{type(exc).__name__}"
        results.append({"email": message["to"], "organization": message["organization"],
                        "status": "sent", "lead_id": lead_id, "crm_status": crm_status})
    sent_count = sum(item["status"] == "sent" for item in results)
    crm_failed_count = sum(item.get("crm_status", "saved") != "saved" for item in results)
    final_status = "completed" if sent_count else "failed"
    growth_store.mark_proposal(proposal_id, final_status, json.dumps(results, ensure_ascii=False))
    return {"status": "sent" if sent_count == len(results) else "partial_or_failed",
            "proposal_id": proposal_id, "sent_count": sent_count,
            "failed_count": len(results) - sent_count, "crm_failed_count": crm_failed_count,
            "results": results,
            "message": "Gönderim sonucu raporlandı. Başarılı gönderimler yerel CRM'e contacted olarak kaydedildi; CRM kayıt hataları ayrıca işaretlendi. Anlaşma kabul edilmedi."}


def run_lead_generation(args: dict[str, Any]) -> str:
    action = str(args.get("action", "status") or "status").lower()
    if action == "status":
        return integration_status() + f"\nLead/satış kayıt dosyası: {growth_store.database_path()}"
    if action in {"add_lead", "save_lead"}:
        result = create_lead(organization=str(args.get("organization", "")), name=str(args.get("name", "")),
                             email=str(args.get("email", "")), platform=str(args.get("platform", "")),
                             profile_url=str(args.get("profile_url", "")), source=str(args.get("source", "manual")),
                             stage=str(args.get("stage", "new")), notes=str(args.get("notes", "")))
        return json.dumps(result, ensure_ascii=False, indent=2)
    if action == "list_leads":
        return json.dumps(growth_store.list_leads(str(args.get("stage", "")), args.get("limit", 50)), ensure_ascii=False, indent=2)
    if action == "update_stage":
        changed = growth_store.update_lead_stage(str(args.get("lead_id", "")), str(args.get("stage", "")))
        return "Lead aşaması güncellendi." if changed else "Bu ID ile lead bulunamadı."
    if action == "draft_outreach":
        return json.dumps(draft_outreach(recipient=str(args.get("name", "")), organization=str(args.get("organization", "")),
                                         product=str(args.get("product", "")), goal=str(args.get("goal", "partnership"))), ensure_ascii=False, indent=2)
    if action == "rank_partners":
        return json.dumps(rank_partners(int(args.get("limit", 20) or 20)), ensure_ascii=False, indent=2)
    if action in {"add_project", "save_project"}:
        project_id = growth_store.save_project({
            "id": str(args.get("project_id", "")), "name": str(args.get("project_name", "")),
            "url": str(args.get("project_url", "")), "description": str(args.get("description", "")),
            "industry": str(args.get("industry", "")), "target_market": str(args.get("target_market", "")),
            "audience": str(args.get("audience", "")),
            "opportunity_types": args.get("opportunity_types", ""),
            "business_model": str(args.get("business_model", "")),
            "stage": str(args.get("project_stage", "idea")), "proof_points": str(args.get("proof_points", "")),
        })
        return json.dumps({"project_id": project_id, "status": "saved_local",
                           "message": "Proje yerel portföye kaydedildi; dışarıyla paylaşılmadı."}, ensure_ascii=False, indent=2)
    if action in {"list_projects", "portfolio"}:
        return json.dumps(growth_store.list_projects(int(args.get("limit", 30) or 30)), ensure_ascii=False, indent=2)
    if action in {"research_opportunities", "find_project_opportunities"}:
        return json.dumps(research_project_opportunities(
            project_id=str(args.get("project_id", "")),
            opportunity_type=str(args.get("opportunity_type", "")),
            target_market=str(args.get("target_market", "")),
            query=str(args.get("research_query", args.get("query", ""))),
            description=str(args.get("description", "")),
            limit=int(args.get("limit", 5) or 5),
            confirmation_phrase=str(args.get("confirmation_phrase", "")),
            search_provider=str(args.get("search_provider", "free") or "free"),
        ), ensure_ascii=False, indent=2)
    if action in {"add_opportunity", "save_opportunity"}:
        opportunity_id = growth_store.save_opportunity({
            "project_id": str(args.get("project_id", "")),
            "organization": str(args.get("organization", "")),
            "opportunity_type": str(args.get("opportunity_type", "")),
            "summary": str(args.get("summary", "")), "source_url": str(args.get("source_url", "")),
            "contact_url": str(args.get("contact_url", "")),
            "contact_email": str(args.get("contact_email", "")),
            "fit_score": args.get("fit_score", 0), "stage": str(args.get("stage", "new")),
            "notes": str(args.get("notes", "")),
        })
        return json.dumps({"opportunity_id": opportunity_id, "status": "saved_local",
                           "message": "Kaynak URL'siyle fırsat aday kaydı CRM'e eklendi."}, ensure_ascii=False, indent=2)
    if action in {"list_opportunities", "rank_opportunities"}:
        return json.dumps(growth_store.list_opportunities(
            project_id=str(args.get("project_id", "")), stage=str(args.get("stage", "")),
            limit=int(args.get("limit", 50) or 50)), ensure_ascii=False, indent=2)
    if action == "update_opportunity_stage":
        changed = growth_store.update_opportunity_stage(str(args.get("opportunity_id", "")),
                                                        str(args.get("stage", "")))
        return "Fırsat aşaması güncellendi." if changed else "Bu ID ile fırsat bulunamadı."
    if action == "gmail_search":
        return json.dumps(search_messages(str(args.get("query", "")), int(args.get("limit", 10) or 10),
                                          account_email=str(args.get("gmail_account", ""))), ensure_ascii=False, indent=2)
    if action == "gmail_read":
        return json.dumps(read_message(str(args.get("message_id", "")),
                                       account_email=str(args.get("gmail_account", ""))), ensure_ascii=False, indent=2)
    if action == "gmail_draft":
        return json.dumps(create_draft(to=str(args.get("email", "")), subject=str(args.get("subject", "")),
                                       body=str(args.get("body", "")), account_email=str(args.get("gmail_account", ""))), ensure_ascii=False, indent=2)
    if action == "gmail_send":
        return json.dumps(send_message(to=str(args.get("email", "")), subject=str(args.get("subject", "")),
                                       body=str(args.get("body", "")), confirmation_phrase=str(args.get("confirmation_phrase", "")),
                                       account_email=str(args.get("gmail_account", ""))), ensure_ascii=False, indent=2)
    if action == "gmail_campaign":
        return json.dumps(gmail_campaign(
            recipients_json=args.get("recipients_json", ""), subject=str(args.get("subject", "")),
            body=str(args.get("body", "")), gmail_account=str(args.get("gmail_account", "")),
            project_id=str(args.get("project_id", "")), proposal_id=str(args.get("proposal_id", "")),
            confirmation_phrase=str(args.get("confirmation_phrase", ""))), ensure_ascii=False, indent=2)
    if action == "record_sale":
        sale_id = growth_store.save_sale(float(args.get("amount", 0)), str(args.get("currency", "TRY")),
                                         str(args.get("channel", "manual")), str(args.get("sale_date", "")), str(args.get("notes", "")))
        return f"Satış yerel kayda eklendi. ID: {sale_id}."
    if action == "sales_report":
        return json.dumps(growth_store.sales_summary(str(args.get("currency", "TRY"))), ensure_ascii=False, indent=2)
    if action == "setup_help":
        return (f"Ürün araştırması ve lead takibi yerel çalışır. Meta/Instagram creator discovery ve TikTok One erişimi için resmi geliştirici uygulaması, hesap izni ve platform onayı gerekir. "
                f"Kişisel profil verisi kazınmaz. Bağlı Gmail ile en çok 5 resmi/sağlanan iş adresine, tam kampanya önizlemesinden sonra tek kullanıcı onayıyla gönderim yapılabilir; otomatik müzakere veya anlaşma kabulü yoktur. Ayar dosyası: {config_path()}")
    return "Lead action status/setup_help/add_lead/list_leads/update_stage/draft_outreach/rank_partners/add_project/list_projects/research_opportunities/add_opportunity/list_opportunities/update_opportunity_stage/gmail_search/gmail_read/gmail_draft/gmail_send/gmail_campaign/record_sale/sales_report olmalı."
