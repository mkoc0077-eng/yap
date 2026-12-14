from __future__ import annotations

import json
import io
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.product_research import calculate_bundle_offer, calculate_product_economics, run_product_research
from actions.content_creator import (estimate_runway_cost, create_content_draft, prepare_runway_video,
                                     confirm_runway_video, estimate_minimax_cost, prepare_minimax_video,
                                     confirm_minimax_video, minimax_task_status)
from actions.marketing_ai import summarize_meta_campaigns, create_ad_copy, propose_meta_action, confirm_meta_action
from actions import growth_store
from actions.brand_profile import save_profile, load_profile
from actions.business_integrations import integration_status, list_gmail_accounts, save_gmail_account
from actions.social_analytics import instagram_report, tiktok_report
from actions.finance_coach import budget_summary, income_plan, campaign_roi
from actions.gmail_client import build_message, read_message, resolve_gmail_account, send_message
from actions.gmail_oauth import GMAIL_SCOPES, connect_gmail_account
from actions.ai_panel import provider_status, run_ai_panel
from actions.autonomous_business import run_autonomous_business
from actions import shopify_manager
from actions import lead_generation
from actions.project_opportunities import (
    research_project_opportunities, _search_free_web, _search_tavily_keyless,
)
import growth_tool_defs


class GrowthModuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / "test.sqlite3")
        self.config = str(Path(self.tmp.name) / "business_integrations.json")
        self.profile = str(Path(self.tmp.name) / "brand_profile.json")
        self.env_patch = patch.dict(os.environ, {
            "JARVIS_GROWTH_DB": self.db,
            "JARVIS_BUSINESS_CONFIG": self.config,
            "JARVIS_BRAND_PROFILE": self.profile,
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.report_dir = Path(self.tmp.name) / "reports"

        def test_data_path(*parts):
            path = self.report_dir.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            return path

        self.report_path_patch = patch("actions.project_opportunities.data_path", side_effect=test_data_path)
        self.report_path_patch.start()
        self.addCleanup(self.report_path_patch.stop)

    def test_unit_economics(self):
        result = calculate_product_economics(sale_price=100, product_cost=40, shipping_cost=10,
                                             ad_cost=15, platform_fee_rate=0.1, other_costs=5)
        self.assertEqual(result["estimated_profit"], 20)
        self.assertEqual(result["estimated_margin_percent"], 20)
        self.assertEqual(result["assessment"], "tahmini kârlı")

    def test_bundle_offer_math_and_separate_order_comparison(self):
        result = calculate_bundle_offer(
            sale_price=100, product_cost=30, shipping_cost=8, platform_fee_rate=0.1,
            other_costs=2, bundle_quantity=3, discount_percent=20,
            target_margin_percent=20, currency="try",
        )
        self.assertEqual(result["regular_total"], 300)
        self.assertEqual(result["offered_price"], 240)
        self.assertEqual(result["order_cost"], 124)
        self.assertEqual(result["estimated_bundle_profit"], 116)
        self.assertEqual(result["estimated_bundle_margin_percent"], 48.33)
        self.assertEqual(result["target_price"], 142.86)
        self.assertEqual(result["maximum_discount_percent"], 52.38)
        self.assertEqual(result["separate_orders_profit"], 150)
        self.assertEqual(result["bundle_profit_vs_separate_orders"], -34)
        self.assertTrue(result["target_margin_met_at_offer"])
        self.assertEqual(result["currency"], "TRY")
        self.assertIn("satış garantisi vermez", result["caveat"])
        self.assertIn("Shopify indirimlerini", result["caveat"])
        self.assertIn("API/LLM çağrısı ya da maliyeti yoktur", result["caveat"])

    def test_bundle_offer_high_target_can_be_infeasible(self):
        result = calculate_bundle_offer(
            sale_price=100, product_cost=50, shipping_cost=10, platform_fee_rate=0.1,
            other_costs=0, bundle_quantity=2, discount_percent=0,
            target_margin_percent=75, currency="USD",
        )
        self.assertEqual(result["target_price"], 733.33)
        self.assertFalse(result["target_reachable_without_discount"])
        self.assertIsNone(result["maximum_discount_percent"])
        self.assertFalse(result["target_margin_met_at_offer"])

    def test_bundle_offer_rejects_invalid_bounds_and_nonfinite_inputs(self):
        base = dict(sale_price=100, product_cost=30, shipping_cost=8, platform_fee_rate=0.1,
                    other_costs=2, bundle_quantity=3, discount_percent=20,
                    target_margin_percent=20, currency="TRY")
        invalid_cases = [
            ({"sale_price": 0}, "Satış fiyatı"),
            ({"sale_price": 1e308}, "sonlu"),
            ({"product_cost": -1}, "maliyetler"),
            ({"shipping_cost": float("nan")}, "sonlu"),
            ({"platform_fee_rate": 1}, "komisyon"),
            ({"bundle_quantity": 1}, "2 ile 10"),
            ({"bundle_quantity": 2.5}, "tam sayı"),
            ({"bundle_quantity": 11}, "2 ile 10"),
            ({"discount_percent": -1}, "İndirim"),
            ({"discount_percent": 81}, "İndirim"),
            ({"target_margin_percent": 81}, "Hedef marj"),
            ({"target_margin_percent": 80, "platform_fee_rate": 0.2}, "paydası pozitif"),
            ({"currency": ""}, "Para birimi"),
        ]
        for override, message in invalid_cases:
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, message):
                calculate_bundle_offer(**{**base, **override})

    def test_bundle_offer_dispatch_returns_json_without_external_calls(self):
        args = {"action": "bundle_offer", "sale_price": 100, "product_cost": 30,
                "shipping_cost": 8, "platform_fee_rate": 0.1, "other_costs": 2,
                "bundle_quantity": 3, "discount_percent": 20,
                "target_margin_percent": 20, "currency": "TRY"}
        with patch("actions.product_research.urlopen", side_effect=AssertionError("network not expected")), \
             patch("actions.product_research.get_provider", side_effect=AssertionError("config not expected")):
            result = json.loads(run_product_research(args))
        self.assertEqual(result["estimated_bundle_profit"], 116)

        product_tool = next(item for item in growth_tool_defs.GROWTH_TOOL_DECLARATIONS
                            if item.get("name") == "product_research")
        props = product_tool["parameters"]["properties"]
        self.assertIn("bundle_offer", props["action"]["enum"])
        self.assertTrue({"bundle_quantity", "discount_percent", "target_margin_percent"}.issubset(props))

    def test_finance_coach_budget_income_and_roi(self):
        budget = budget_summary(income=10000, fixed_costs=3000, variable_costs=1500,
                                debt_payments=1000, savings_target=2000)
        self.assertEqual(budget["cash_after_savings"], 2500)
        self.assertEqual(budget["assessment"], "aylık plan pozitif")

        plan = income_plan(target_monthly_income=12000, current_monthly_income=5000,
                           available_hours_per_week=10, starting_budget=500)
        self.assertEqual(plan["monthly_gap"], 7000)
        self.assertGreaterEqual(len(plan["ideas"]), 4)

        roi = campaign_roi(revenue=2500, ad_spend=1000, other_costs=250)
        self.assertEqual(roi["estimated_profit"], 1250)
        self.assertEqual(roi["roas"], 2.5)

    def test_gmail_message_and_exact_confirmation(self):
        raw = build_message(to="partner@example.com", subject="İş birliği", body="Merhaba")
        self.assertTrue(raw)
        with patch("actions.gmail_client._gmail_request") as mocked:
            result = send_message(to="partner@example.com", subject="İş birliği", body="Merhaba", confirmation_phrase="EVET")
            self.assertEqual(result["status"], "not_sent")
            mocked.assert_not_called()
        with patch("actions.gmail_client.resolve_gmail_account", return_value={"email": "account-one@example.test"}), \
             patch("actions.gmail_client._gmail_request", return_value={"id": "sent-id"}) as send:
            result = send_message(to="partner@example.com", subject="İş birliği", body="Merhaba",
                                  confirmation_phrase="ONAYLIYORUM", account_email="account-one@example.test")
        self.assertEqual(result["status"], "sent")
        self.assertEqual(result["message_id"], "sent-id")
        self.assertEqual(send.call_args.args[0], "messages/send")

    def test_source_mode_migrates_integration_config_to_private_user_data(self):
        from actions import business_integrations
        legacy = Path(self.tmp.name) / "legacy" / "business_integrations.json"
        legacy.parent.mkdir(parents=True)
        original = {"instagram": {"access_token": "legacy-test-token", "user_id": "123456"},
                    "shopify": {"stores": [{"domain": "keep.myshopify.com", "admin_access_token": "test"}]}}
        legacy.write_text(json.dumps(original), encoding="utf-8")
        user_config = Path(self.tmp.name) / "xdg-config"
        is_legacy_repo_path = lambda candidate: Path(candidate).resolve() == legacy.resolve()
        with patch.dict(os.environ, {"JARVIS_BUSINESS_CONFIG": "", "XDG_CONFIG_HOME": str(user_config)}), \
             patch("actions.business_integrations._legacy_source_config_path", return_value=legacy), \
             patch("actions.business_integrations._inside_repo", side_effect=is_legacy_repo_path):
            target = business_integrations.config_path()
            loaded = business_integrations.load_integrations()
            loaded["instagram"]["access_token"] = "updated-test-token"
            business_integrations.save_integrations(loaded)
        self.assertEqual(target, user_config / "JARVIS" / "config" / "business_integrations.json")
        self.assertFalse(business_integrations._inside_repo(target))
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["instagram"]["access_token"],
                         "updated-test-token")
        legacy_after = legacy.read_text(encoding="utf-8")
        self.assertNotIn("legacy-test-token", legacy_after)
        self.assertEqual(json.loads(legacy_after), business_integrations.DEFAULT_CONFIG)
        if os.name != "nt":
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)

    def test_existing_private_config_keeps_current_values_and_scrubs_legacy_file(self):
        from actions import business_integrations
        legacy = Path(self.tmp.name) / "legacy" / "business_integrations.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text(json.dumps({
            "instagram": {"access_token": "legacy-test-token", "user_id": "legacy-user"},
            "shopify": {"stores": [{"domain": "keep.myshopify.com", "admin_access_token": "shopify-test-token"}]},
        }), encoding="utf-8")
        user_config = Path(self.tmp.name) / "xdg-config"
        target = user_config / "JARVIS" / "config" / "business_integrations.json"
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps({"instagram": {"access_token": "private-current-token", "user_id": "current-user"}}),
                          encoding="utf-8")
        is_legacy_repo_path = lambda candidate: Path(candidate).resolve() == legacy.resolve()
        with patch.dict(os.environ, {"JARVIS_BUSINESS_CONFIG": "", "XDG_CONFIG_HOME": str(user_config)}), \
             patch("actions.business_integrations._legacy_source_config_path", return_value=legacy), \
             patch("actions.business_integrations._inside_repo", side_effect=is_legacy_repo_path):
            resolved = business_integrations.config_path()
        private = json.loads(resolved.read_text(encoding="utf-8"))
        self.assertEqual(private["instagram"]["access_token"], "private-current-token")
        self.assertEqual(private["shopify"]["stores"][0]["admin_access_token"], "shopify-test-token")
        legacy_after = legacy.read_text(encoding="utf-8")
        self.assertNotIn("legacy-test-token", legacy_after)
        self.assertNotIn("shopify-test-token", legacy_after)
        self.assertEqual(json.loads(legacy_after), business_integrations.DEFAULT_CONFIG)

    def test_gmail_multiple_accounts_are_separate_and_secrets_are_redacted(self):
        save_gmail_account(client_id="desktop-client", client_secret="oauth-secret",
                           email="account-one@example.test", refresh_token="refresh-one")
        save_gmail_account(client_id="desktop-client", client_secret="oauth-secret",
                           email="account-two@example.test", refresh_token="refresh-two")
        self.assertEqual(list_gmail_accounts(), ["account-one@example.test", "account-two@example.test"])
        self.assertEqual(resolve_gmail_account()["email"], "account-two@example.test")
        self.assertEqual(resolve_gmail_account("account-one@example.test")["refresh_token"], "refresh-one")
        status = integration_status()
        self.assertIn("Gmail: 2 hesap bağlı", status)
        for secret in ("oauth-secret", "refresh-one", "refresh-two"):
            self.assertNotIn(secret, status)

    def test_gmail_desktop_oauth_uses_minimal_scopes_and_saves_each_mailbox(self):
        from unittest.mock import Mock
        flow = SimpleNamespace(run_local_server=Mock(return_value=SimpleNamespace(
            token="access-token", refresh_token="refresh-token")))
        with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_config", return_value=flow) as factory, \
             patch("actions.gmail_oauth._get_account_email", return_value="account-one@example.test"):
            result = connect_gmail_account(client_id="desktop-id", client_secret="desktop-secret")
        self.assertEqual(result, {"email": "account-one@example.test", "status": "connected"})
        self.assertEqual(list_gmail_accounts(), ["account-one@example.test"])
        kwargs = factory.call_args.kwargs
        self.assertEqual(kwargs["scopes"], GMAIL_SCOPES)
        self.assertIn("https://www.googleapis.com/auth/gmail.compose", GMAIL_SCOPES)
        self.assertTrue(kwargs["autogenerate_code_verifier"])
        flow.run_local_server.assert_called_once()
        oauth_kwargs = flow.run_local_server.call_args.kwargs
        self.assertEqual(oauth_kwargs["access_type"], "offline")
        self.assertEqual(oauth_kwargs["prompt"], "consent select_account")

    def test_gmail_read_message_returns_plain_text_without_html_scripts(self):
        import base64
        save_gmail_account(client_id="desktop-client", client_secret="oauth-secret",
                           email="account-one@example.test", refresh_token="refresh-token")
        plain = base64.urlsafe_b64encode("Merhaba, proje bağlantısı burada.".encode()).decode().rstrip("=")
        html = base64.urlsafe_b64encode(b"<p>Gorunen metin</p><script>secret code</script>").decode().rstrip("=")
        payload = {"snippet": "Merhaba", "payload": {"mimeType": "multipart/alternative", "headers": [
            {"name": "From", "value": "team@example.org"}, {"name": "Subject", "value": "Proje"}], "parts": [
            {"mimeType": "text/plain", "body": {"data": plain}},
            {"mimeType": "text/html", "body": {"data": html}}]}}
        with patch("actions.gmail_client._gmail_request", return_value=payload) as mocked:
            message = read_message("abc_123")
        self.assertEqual(message["from"], "team@example.org")
        self.assertEqual(message["subject"], "Proje")
        self.assertIn("proje bağlantısı", message["body_text"])
        self.assertNotIn("secret code", message["body_text"])
        self.assertIn("güvenilmeyen", message["note"])
        mocked.assert_called_once_with("messages/abc_123?format=full", account_email="account-one@example.test")

    def test_gmail_tool_routes_selected_account_to_search_and_read(self):
        with patch("actions.lead_generation.search_messages", return_value={"messages": []}) as search, \
             patch("actions.lead_generation.read_message", return_value={"subject": "Proje"}) as read:
            lead_generation.run_lead_generation({"action": "gmail_search", "query": "Lovable",
                                                 "gmail_account": "account-one@example.test"})
            lead_generation.run_lead_generation({"action": "gmail_read", "message_id": "message-1",
                                                 "gmail_account": "account-two@example.test"})
        search.assert_called_once_with("Lovable", 10, account_email="account-one@example.test")
        read.assert_called_once_with("message-1", account_email="account-two@example.test")

    def test_gmail_campaign_needs_one_preview_approval_and_logs_sent_leads(self):
        save_gmail_account(client_id="desktop-client", client_secret="oauth-secret",
                           email="account-one@example.test", refresh_token="refresh-token")
        recipients = [
            {"organization": "CarrefourSA", "name": "İş Ortaklıkları Ekibi",
             "email": "partnerships@carrefoursa.example", "source_url": "https://carrefoursa.example/contact"},
            {"organization": "Örnek Kurum", "name": "", "email": "info@example.org",
             "source_url": "https://example.org/contact"},
        ]
        base = {"action": "gmail_campaign", "recipients_json": json.dumps(recipients),
                "subject": "{organization} için iş birliği", "body": "Merhaba {name}, kısa proje tanıtımımız.",
                "gmail_account": "account-one@example.test", "project_id": "project-1"}
        preview = json.loads(lead_generation.run_lead_generation(base))
        self.assertEqual(preview["status"], "confirmation_required")
        self.assertEqual(len(preview["preview"]["Alıcılar ve gönderilecek tam içerik"]), 2)
        self.assertIn("CarrefourSA için iş birliği", preview["preview"]["Alıcılar ve gönderilecek tam içerik"][0]["subject"])
        self.assertEqual(growth_store.list_leads(), [])

        confirm = {**base, "proposal_id": preview["proposal_id"]}
        with patch("actions.lead_generation.send_message") as send, patch("actions.lead_generation.time.sleep"):
            denied = json.loads(lead_generation.run_lead_generation({**confirm, "confirmation_phrase": "EVET"}))
            self.assertEqual(denied["status"], "confirmation_required")
            send.assert_not_called()
            send.return_value = {"status": "sent", "message_id": "sent-id"}
            result = json.loads(lead_generation.run_lead_generation({**confirm, "confirmation_phrase": "ONAYLIYORUM"}))
            self.assertEqual(result["status"], "sent")
            self.assertEqual(result["sent_count"], 2)
            self.assertEqual(send.call_count, 2)
            repeated = json.loads(lead_generation.run_lead_generation({**confirm, "confirmation_phrase": "ONAYLIYORUM"}))
            self.assertEqual(repeated["status"], "not_sent")
            self.assertEqual(send.call_count, 2)
        leads = growth_store.list_leads(stage="contacted")
        self.assertEqual({lead["email"] for lead in leads}, {"partnerships@carrefoursa.example", "info@example.org"})

    def test_gmail_campaign_caps_recipients_and_requires_public_source(self):
        recipients = [{"organization": "Kurum", "email": f"contact{i}@example.org",
                       "source_url": "https://example.org/contact"} for i in range(6)]
        with self.assertRaisesRegex(ValueError, "en fazla 5"):
            lead_generation.gmail_campaign(recipients_json=recipients, subject="Konu", body="Gövde")
        with self.assertRaisesRegex(ValueError, "HTTPS kaynak"):
            lead_generation.gmail_campaign(recipients_json=[{"organization": "Kurum", "email": "contact@example.org"}],
                                           subject="Konu", body="Gövde")

    def test_pending_proposal_can_only_be_claimed_once(self):
        proposal_id = growth_store.create_proposal("gmail_campaign", {"test": True}, "preview")
        self.assertTrue(growth_store.claim_proposal(proposal_id))
        self.assertFalse(growth_store.claim_proposal(proposal_id))
        self.assertEqual(growth_store.get_proposal(proposal_id)["status"], "executing")

    def test_research_query_is_not_confused_with_gmail_search_query(self):
        with patch("actions.lead_generation.research_project_opportunities",
                   return_value={"status": "confirmation_required"}) as research:
            lead_generation.run_lead_generation({
                "action": "research_opportunities", "project_id": "project-1",
                "research_query": "CarrefourSA ortaklıkları", "query": "from:person@example.org",
                "description": "Küçük işletmeler için e-ticaret destek aracı",
                "search_provider": "both",
            })
        self.assertEqual(research.call_args.kwargs["query"], "CarrefourSA ortaklıkları")
        self.assertEqual(research.call_args.kwargs["description"], "Küçük işletmeler için e-ticaret destek aracı")
        self.assertEqual(research.call_args.kwargs["search_provider"], "both")

    def test_project_description_tool_schema_and_legacy_repair(self):
        lead_tool = next(item for item in growth_tool_defs.GROWTH_TOOL_DECLARATIONS
                         if item.get("name") == "lead_generation")
        self.assertIn("description", lead_tool["parameters"]["properties"])
        self.assertIn("action", lead_tool["parameters"]["required"])
        self.assertIn("research_opportunities",
                      lead_tool["parameters"]["properties"]["action"]["enum"])
        self.assertEqual(lead_tool["parameters"]["properties"]["search_provider"]["enum"],
                         ["free", "google", "both"])

        legacy_id = growth_store.save_project({"name": "Legacy project", "description": ""})
        missing = research_project_opportunities(project_id=legacy_id)
        self.assertEqual(missing["status"], "project_details_required")
        preview = research_project_opportunities(
            project_id=legacy_id, description="Küçük işletmeler için e-ticaret yönetim uygulaması")
        self.assertEqual(preview["status"], "confirmation_required")
        self.assertEqual(growth_store.get_project(legacy_id)["description"],
                         "Küçük işletmeler için e-ticaret yönetim uygulaması")

        existing_id = growth_store.save_project({"name": "Described project", "description": "Kaydedilmiş doğru özet"})
        preview_existing = research_project_opportunities(
            project_id=existing_id, description="Bu araştırmada kullanılması gereken yeni kısa özet")
        self.assertEqual(preview_existing["preview"]["description_sent"],
                         "Bu araştırmada kullanılması gereken yeni kısa özet")
        self.assertEqual(growth_store.get_project(existing_id)["description"], "Kaydedilmiş doğru özet")

        response = SimpleNamespace(text="Araştırma özeti.", candidates=[])
        with patch("actions.project_opportunities.get_gemini_api_key", return_value="test-key"), \
             patch("actions.project_opportunities._call_grounded_search", return_value=response) as search:
            result = research_project_opportunities(
                project_id=existing_id,
                description="Bu araştırmada kullanılması gereken yeni kısa özet",
                confirmation_phrase="ONAYLIYORUM",
                search_provider="google",
            )
        self.assertEqual(result["status"], "no_verified_sources")
        self.assertIn("Açıklama: Bu araştırmada kullanılması gereken yeni kısa özet",
                      search.call_args.args[0])
        self.assertEqual(growth_store.get_project(existing_id)["description"], "Kaydedilmiş doğru özet")
        long_description = "x" * 5000
        long_preview = research_project_opportunities(
            project_id=existing_id, description=long_description)
        self.assertEqual(long_preview["status"], "confirmation_required")
        self.assertEqual(long_preview["preview"]["description_sent"], long_description[:280])
        self.assertIn(long_description[:280], long_preview["preview"]["search_queries"][0])

    def test_lovable_project_portfolio_and_opportunity_crm(self):
        with self.assertRaises(ValueError):
            growth_store.save_project({"name": "Private", "url": "https://demo.example.com/?token=secret"})
        saved = json.loads(lead_generation.run_lead_generation({
            "action": "add_project", "project_name": "Jarwis Demo", "project_url": "https://demo.example.com",
            "description": "İşletmeler için yapay zekâlı büyüme asistanı", "industry": "SaaS",
            "target_market": "Türkiye", "opportunity_types": "partnership,licensing",
            "business_model": "abonelik veya lisans",
        }))
        project_id = saved["project_id"]
        projects = json.loads(lead_generation.run_lead_generation({"action": "list_projects"}))
        self.assertEqual(projects[0]["id"], project_id)
        self.assertEqual(projects[0]["opportunity_types"], "partnership,licensing")

        with self.assertRaises(ValueError):
            growth_store.save_opportunity({"project_id": project_id, "organization": "Company",
                "opportunity_type": "partnership", "summary": "Potential", "source_url": "http://example.com"})
        opportunity_id = growth_store.save_opportunity({
            "project_id": project_id, "organization": "Resmi Hızlandırıcı", "opportunity_type": "partnership",
            "summary": "Programın resmi ortak başvuru sayfası bulundu.", "source_url": "https://example.com/program",
            "contact_url": "https://example.com/contact", "fit_score": 76,
        })
        result = json.loads(lead_generation.run_lead_generation({
            "action": "list_opportunities", "project_id": project_id,
        }))
        self.assertEqual(result[0]["id"], opportunity_id)
        self.assertEqual(result[0]["fit_score"], 76)

    def test_project_opportunity_search_requires_consent_and_keeps_citations(self):
        sparse_id = growth_store.save_project({"name": "Eksik Proje", "description": "", "target_market": "Türkiye"})
        market_id = growth_store.save_project({"name": "Pazar Eksik", "description": "Bir SaaS projesi"})
        sparse = research_project_opportunities(project_id=sparse_id)
        self.assertEqual(sparse["status"], "project_details_required")
        self.assertIn("Bir cümlelik kısa tanıtım yeterli", sparse["message"])
        market_preview = research_project_opportunities(project_id=market_id)
        self.assertEqual(market_preview["status"], "confirmation_required")
        self.assertEqual(market_preview["preview"]["market"], "Türkiye")
        self.assertTrue(market_preview["preview"]["market_assumed"])
        project_id = growth_store.save_project({"name": "Test SaaS", "url": "https://demo.example.com",
            "description": "E-ticaret araçları", "industry": "SaaS", "target_market": "Türkiye",
            "opportunity_types": ["partnership", "investment"]})
        with patch("actions.project_opportunities._call_grounded_search") as search:
            preview = research_project_opportunities(project_id=project_id, search_provider="google")
            self.assertEqual(preview["status"], "confirmation_required")
            self.assertIn("5.000 grounding", preview["preview"]["billing_note"])
            self.assertIn("ücretsiz API katmanında kullanılamaz", preview["preview"]["billing_note"])
            self.assertIn("açıklama", preview["preview"]["data_sent"])
            search.assert_not_called()

            response = SimpleNamespace(
                text="Resmi hızlandırıcı programı bir aday olabilir.",
                candidates=[SimpleNamespace(grounding_metadata=SimpleNamespace(
                    web_search_queries=["Türkiye SaaS hızlandırıcı"],
                    grounding_chunks=[SimpleNamespace(web=SimpleNamespace(
                        uri="https://example.com/accelerator", title="Resmi Program"))],
                ))],
            )
            with patch("actions.project_opportunities.get_gemini_api_key", return_value="test-key"), \
                 patch("actions.project_opportunities._call_grounded_search", return_value=response):
                result = research_project_opportunities(project_id=project_id,
                    opportunity_type="partnership", confirmation_phrase="ONAYLIYORUM",
                    search_provider="google")
        self.assertEqual(result["status"], "research_complete")
        self.assertFalse(result["saved_to_crm"])
        self.assertEqual(result["sources"][0]["url"], "https://example.com/accelerator")
        self.assertEqual(result["search_queries"], ["Türkiye SaaS hızlandırıcı"])
        self.assertEqual(growth_store.list_opportunities(project_id=project_id), [])

    def test_free_search_uses_tavily_without_gemini_and_writes_report(self):
        project_id = growth_store.save_project({
            "name": "Ücretsiz Arama SaaS", "description": "Küçük işletmelere e-ticaret aracı",
            "industry": "SaaS", "target_market": "Türkiye",
        })
        bundle = {
            "answer": "Tavily: Resmi program e-ticaret ortaklarına açık olabilir.",
            "queries": ["Ücretsiz Arama SaaS SaaS Türkiye iş ortaklığı"],
            "sources": [{
                "title": "Resmi program", "url": "https://program.example.org/apply(program)",
                "snippet": "SaaS ortakları için başvuru programı.", "provider": "Tavily anahtarsız",
            }],
            "errors": [], "unavailable": False, "warnings": [],
            "used_backends": ["tavily_keyless"], "backend": "tavily_keyless",
        }
        with patch("actions.project_opportunities.get_gemini_api_key") as get_gemini_key, \
             patch("actions.project_opportunities._search_free_web", return_value=bundle) as free_search, \
             patch("actions.project_opportunities._call_grounded_search") as google_search:
            preview = research_project_opportunities(project_id=project_id)
            self.assertEqual(preview["status"], "confirmation_required")
            self.assertEqual(preview["preview"]["search_provider"], "free")
            self.assertIn("Tavily", preview["preview"]["service"])
            self.assertIn("hız sınırı", preview["preview"]["billing_note"])
            self.assertIn("Küçük işletmelere e-ticaret aracı", preview["preview"]["search_queries"][0])
            free_search.assert_not_called()

            result = research_project_opportunities(
                project_id=project_id, confirmation_phrase="ONAYLIYORUM", search_provider="free")
        self.assertEqual(result["status"], "research_complete")
        self.assertEqual(result["search_provider"], "free")
        self.assertEqual(result["sources"][0]["provider"], "Tavily anahtarsız")
        self.assertEqual(result["answer_source"], "Tavily anahtarsız yanıt")
        free_search.assert_called_once()
        get_gemini_key.assert_not_called()
        google_search.assert_not_called()
        report_path = Path(result["report_path"])
        self.assertTrue(report_path.exists())
        report = report_path.read_text(encoding="utf-8")
        self.assertIn("Tavily: Resmi program", report)
        self.assertIn("## References", report)
        self.assertIn('[1]: https://program.example.org/apply%28program%29 "Resmi program"', report)

    def test_free_metasearch_normalizes_results_and_filters_unsafe_urls(self):
        calls = []
        rows = {
            "duckduckgo": [
                {"title": "DDG source", "href": "https://public.example.org/path", "body": "public"},
                {"title": "Unsafe HTTP", "href": "http://public.example.org", "body": "ignore"},
                {"title": "Unsafe private", "href": "https://127.0.0.1/admin", "body": "ignore"},
            ],
            "mojeek": [
                {"title": "Duplicate", "href": "https://public.example.org/path", "body": "duplicate"},
                {"title": "Mojeek source", "href": "https://other.example.org/page", "body": "public"},
            ],
            "startpage": [],
        }

        class FakeDDGS:
            def __init__(self, timeout):
                self.timeout = timeout

            def text(self, query, **kwargs):
                calls.append((self.timeout, query, kwargs))
                return rows[kwargs["backend"]]

        fake_module = ModuleType("ddgs")
        fake_module.DDGS = FakeDDGS
        tavily_limited = {
            "answer": "", "sources": [], "queries": ["SaaS partner"],
            "errors": ["tavily_keyless"], "error_code": "429",
            "unavailable": False, "backend": "tavily_keyless",
        }
        with patch("actions.project_opportunities._search_tavily_keyless", return_value=tavily_limited), \
             patch.dict(sys.modules, {"ddgs": fake_module}):
            result = _search_free_web(["SaaS partner"], market="Türkiye", max_results=5)

        self.assertEqual(len(calls), 3)
        self.assertTrue(all(call[0] == 8 for call in calls))
        self.assertTrue(all(call[2]["region"] == "tr-tr" for call in calls))
        self.assertEqual([item["provider"] for item in result["sources"]], ["DuckDuckGo", "Mojeek"])
        self.assertEqual(len(result["sources"]), 2)
        self.assertTrue(all(item["url"].startswith("https://") for item in result["sources"]))
        self.assertEqual(result["error_code"], "429")
        self.assertIn("Tavily anahtarsız erişimi", result["warnings"][0])

    def test_tavily_keyless_request_has_no_api_key_and_filters_untrusted_urls(self):
        response = {
            "answer": "Kamuya açık bir program bulundu.",
            "results": [
                {"title": "Resmi kaynak", "url": "https://public.example.org/apply", "content": "Başvuru açık."},
                {"title": "Unsafe HTTP", "url": "http://public.example.org", "content": "ignore"},
                {"title": "Unsafe private", "url": "https://127.0.0.1/admin", "content": "ignore"},
            ],
        }
        with patch("actions.project_opportunities.urlopen",
                   return_value=io.BytesIO(json.dumps(response).encode("utf-8"))) as opened:
            result = _search_tavily_keyless("SaaS iş ortaklığı", max_results=5)

        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.tavily.com/search")
        self.assertEqual(request.get_header("X-tavily-access-mode"), "keyless")
        self.assertFalse(request.has_header("Authorization"))
        self.assertNotIn("api_key", json.loads(request.data.decode("utf-8")))
        self.assertEqual(result["answer"], "Kamuya açık bir program bulundu.")
        self.assertEqual([source["url"] for source in result["sources"]], ["https://public.example.org/apply"])
        self.assertEqual(result["sources"][0]["provider"], "Tavily anahtarsız")

    def test_windows_launcher_reinstalls_when_requirements_change(self):
        root = Path(__file__).resolve().parents[1]
        launcher = (root / "BASLAT.ps1").read_text(encoding="utf-8")
        requirements = (root / "sistem" / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("Get-FileHash -Path $REQUIREMENTS -Algorithm SHA256", launcher)
        self.assertIn("-eq $REQUIREMENTS_HASH", launcher)
        self.assertIn("-Value $REQUIREMENTS_HASH", launcher)
        self.assertIn("ddgs>=9.16.0,<10", requirements)

    def test_free_search_failure_never_silently_falls_back_to_google(self):
        project_id = growth_store.save_project({"name": "No result", "description": "SaaS project"})
        bundle = {"queries": ["SaaS partner"], "sources": [],
                  "errors": ["duckduckgo", "mojeek", "startpage"], "unavailable": False}
        with patch("actions.project_opportunities.get_gemini_api_key", return_value="test-key"), \
             patch("actions.project_opportunities._search_free_web", return_value=bundle), \
             patch("actions.project_opportunities._call_grounded_search") as google_search:
            result = research_project_opportunities(
                project_id=project_id, confirmation_phrase="ONAYLIYORUM", search_provider="free")
        self.assertEqual(result["status"], "free_search_unavailable")
        self.assertIn("Ücretli/Google aramasına otomatik geçilmedi", result["message"])
        google_search.assert_not_called()

    def test_both_provider_merges_google_and_free_sources(self):
        project_id = growth_store.save_project({"name": "Combined search", "description": "SaaS"})
        bundle = {"queries": ["free query"], "sources": [{
            "title": "Free result", "url": "https://free.example.org/program",
            "snippet": "Public program", "provider": "DuckDuckGo",
        }], "errors": [], "unavailable": False}
        google_response = SimpleNamespace(
            text="Google ile doğrulanan bir program.",
            candidates=[SimpleNamespace(grounding_metadata=SimpleNamespace(
                web_search_queries=["google query"],
                grounding_chunks=[SimpleNamespace(web=SimpleNamespace(
                    uri="https://google.example.org/program", title="Google result"))],
            ))],
        )
        with patch("actions.project_opportunities.get_gemini_api_key", return_value="test-key"), \
             patch("actions.project_opportunities._search_free_web", return_value=bundle), \
             patch("actions.project_opportunities._call_grounded_search", return_value=google_response):
            result = research_project_opportunities(
                project_id=project_id, confirmation_phrase="ONAYLIYORUM", search_provider="both")
        self.assertEqual(result["status"], "research_complete")
        self.assertEqual(result["search_queries"], ["free query", "google query"])
        self.assertEqual({source["provider"] for source in result["sources"]},
                         {"DuckDuckGo", "Google Search"})
        self.assertEqual(result["answer_source"], "Google Search grounding ve Gemini")
        self.assertTrue(Path(result["report_path"]).exists())

    def test_research_api_errors_report_status_without_raw_payload(self):
        project_id = growth_store.save_project({"name": "Diagnostic project", "description": "Kısa proje açıklaması"})

        class ApiFailure(Exception):
            def __init__(self, code, text):
                self.code = code
                super().__init__(text)

        cases = [(429, "RESOURCE_EXHAUSTED private_error_detail", "quota"),
                 (503, "SERVICE_UNAVAILABLE private_error_detail", "transient"),
                 (403, "PERMISSION_DENIED private_error_detail", "auth"),
                 (504, "ReadTimeout private_error_detail", "timeout")]
        for code, text, category in cases:
            with self.subTest(code=code), \
                 patch("actions.project_opportunities.get_gemini_api_key", return_value="test-key"), \
                 patch("actions.project_opportunities._call_grounded_search",
                       side_effect=ApiFailure(code, text)):
                result = research_project_opportunities(
                    project_id=project_id, confirmation_phrase="ONAYLIYORUM",
                    search_provider="google")
            self.assertEqual(result["status"], "research_failed")
            self.assertEqual(result["api_code"], str(code))
            self.assertEqual(result["error_category"], category)
            self.assertNotIn("private_error_detail", json.dumps(result))
            self.assertNotIn("test-key", json.dumps(result))
            if category == "timeout":
                self.assertIn("120 saniye", result["message"])

    def test_ai_panel_reports_real_provider_state(self):
        status = provider_status()
        self.assertTrue(status["manus"]["configured"])
        self.assertIn("gemini", status)
        self.assertIn("openai", status)
        self.assertIn("provider_order", status)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            result = run_ai_panel({"action": "second_opinion", "prompt": "Shopify ürün fikrini değerlendir"})
            self.assertIn("ANTHROPIC_API_KEY ayarlanmamış", result["text"])

    def test_negative_margin_and_validation(self):
        result = calculate_product_economics(sale_price=20, product_cost=30)
        self.assertLess(result["estimated_profit"], 0)
        with self.assertRaises(ValueError):
            calculate_product_economics(sale_price=10, product_cost=2, platform_fee_rate=1)

    def test_runway_cost_estimate(self):
        estimate = estimate_runway_cost("gen4.5", 5)
        self.assertEqual(estimate["credits"], 60)
        self.assertEqual(estimate["estimated_usd"], 0.6)
        with self.assertRaises(ValueError):
            estimate_runway_cost("unknown", 5)

    def test_minimax_estimates_and_rejects_unsupported_settings(self):
        low = estimate_minimax_cost("MiniMax-H3-Max", 5, "480P")
        higher = estimate_minimax_cost("MiniMax-H3-Max", 5, "768P")
        self.assertEqual(low["estimated_usd"], 0.25)
        self.assertEqual(higher["estimated_usd"], 0.4)
        self.assertFalse(low["tax_included"])
        with self.assertRaises(ValueError):
            estimate_minimax_cost("MiniMax-H3-Max", 4, "480P")
        with self.assertRaises(ValueError):
            estimate_minimax_cost("MiniMax-H3", 5, "480P")

    def test_minimax_video_is_proposed_but_not_started(self):
        result = prepare_minimax_video(prompt="A clean product demo")
        self.assertTrue(result["proposal_id"])
        self.assertIn("$0.25", result["preview"])
        stored = growth_store.get_proposal(result["proposal_id"])
        self.assertEqual(stored["action_type"], "minimax_video")
        self.assertEqual(stored["status"], "pending")
        with self.assertRaises(ValueError):
            prepare_minimax_video(prompt="demo", ratio="adaptive")

    def test_minimax_needs_exact_confirmation_and_uses_official_endpoint(self):
        proposal = prepare_minimax_video(prompt="A clean product demo")
        Path(self.config).write_text(json.dumps({"minimax": {"api_key": "MINIMAX_SECRET"}}), encoding="utf-8")
        with patch("actions.content_creator.urlopen") as mocked:
            denied = confirm_minimax_video(proposal["proposal_id"], "EVET")
            self.assertIn("ONAYLIYORUM", denied["error"])
            mocked.assert_not_called()

            class Response:
                headers = {}
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def read(self, size=-1): return b'{"task_id":"123456789"}'

            mocked.return_value = Response()
            result = confirm_minimax_video(proposal["proposal_id"], "ONAYLIYORUM")
            request = mocked.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.minimax.io/v2/video_generation")
            body = json.loads(request.data)
            self.assertEqual(body["model"], "MiniMax-H3-Max")
            self.assertEqual(body["duration"], 5)
            self.assertEqual(body["resolution"], "480P")
            self.assertEqual(body["content"][0]["text"], "A clean product demo")
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(headers["authorization"], "Bearer MINIMAX_SECRET")
            self.assertNotIn("MINIMAX_SECRET", request.data.decode())
            self.assertEqual(result["task_id"], "123456789")
            self.assertEqual(result["estimate"]["estimated_usd"], 0.25)

    def test_minimax_status_downloads_temporary_output_to_user_data_dir(self):
        Path(self.config).write_text(json.dumps({"minimax": {"api_key": "MINIMAX_SECRET"}}), encoding="utf-8")

        class Response:
            def __init__(self, payload, headers=None):
                self.payload = payload
                self.headers = headers or {}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1):
                data, self.payload = self.payload, b""
                return data

        out_dir = Path(self.tmp.name) / "user-videos"
        with patch("actions.content_creator._minimax_output_dir", return_value=out_dir), \
             patch("actions.content_creator.urlopen", side_effect=[
                 Response(b'{"task":{"id":"123456789","status":"succeeded","content":{"url":"https://cdn.hailuoai.com/video.mp4"}}}'),
                 Response(b"fake-mp4", {"Content-Length": "8"}),
             ]) as mocked:
            result = minimax_task_status("123456789")
        self.assertEqual(result["status"], "succeeded")
        saved = Path(result["local_video_path"])
        self.assertEqual(saved.read_bytes(), b"fake-mp4")
        self.assertEqual(mocked.call_count, 2)
        self.assertNotIn("MINIMAX_SECRET", json.dumps(result))

    def test_video_is_proposed_not_started(self):
        result = prepare_runway_video(prompt="A clean product demo", model="gen4_turbo", duration_seconds=4)
        self.assertTrue(result["proposal_id"])
        stored = growth_store.get_proposal(result["proposal_id"])
        self.assertEqual(stored["action_type"], "runway_video")
        self.assertEqual(stored["status"], "pending")

    def test_runway_needs_exact_confirmation_and_uses_official_endpoint(self):
        proposal = prepare_runway_video(prompt="A clean product demo", model="gen4_turbo", duration_seconds=4)
        Path(self.config).write_text(json.dumps({"runway": {"api_key": "RUNWAY_SECRET"}}), encoding="utf-8")
        with patch("actions.content_creator.urlopen") as mocked:
            denied = confirm_runway_video(proposal["proposal_id"], "EVET")
            self.assertIn("ONAYLIYORUM", str(denied))
            mocked.assert_not_called()

            class Response:
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def read(self): return b'{"id":"test-task-id","status":"PENDING"}'

            mocked.return_value = Response()
            confirm_runway_video(proposal["proposal_id"], "ONAYLIYORUM")
            request = mocked.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.dev.runwayml.com/v1/image_to_video")
            self.assertNotIn("promptImage", json.loads(request.data))
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(headers["authorization"], "Bearer RUNWAY_SECRET")

    def test_social_reports_use_bearer_headers_and_official_fields(self):
        Path(self.config).write_text(json.dumps({
            "instagram": {"user_id": "ig-123", "access_token": "IG_SECRET"},
            "tiktok": {"open_id": "tt-123", "access_token": "TT_SECRET"},
        }), encoding="utf-8")

        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.payload).encode()

        with patch("actions.social_analytics.urlopen", side_effect=[
            Response({"data": [{"name": "reach", "values": [{"value": 12}]}],
                      "error": {"code": "ok", "message": ""}}),
        ]) as mocked:
            result = instagram_report()
            request = mocked.call_args.args[0]
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(headers["authorization"], "Bearer IG_SECRET")
            self.assertEqual(request.full_url.split("?", 1)[0],
                             "https://graph.instagram.com/v26.0/ig-123/insights")
            self.assertNotIn("access_token", request.full_url)
            self.assertEqual(result["data"][0]["name"], "reach")

        with patch("actions.social_analytics.urlopen", side_effect=[
            Response({"data": {"user": {"follower_count": 12}}, "error": {"code": "ok", "message": ""}}),
            Response({"data": {"videos": [{"view_count": 99}]}, "error": {"code": "ok", "message": ""}}),
        ]) as mocked:
            result = tiktok_report()
            first, second = [call.args[0] for call in mocked.call_args_list]
            self.assertIn("follower_count", first.full_url)
            self.assertIn("view_count", second.full_url)
            self.assertEqual(second.get_method(), "POST")
            self.assertEqual(result["profile"]["follower_count"], 12)
            self.assertEqual(result["videos"][0]["view_count"], 99)
            for request in (first, second):
                headers = {key.lower(): value for key, value in request.header_items()}
                self.assertTrue(headers["authorization"].startswith("Bearer "))
                self.assertNotIn("access_token", request.full_url)

    def test_instagram_broker_oauth_uses_validated_https_and_saves_locally(self):
        from actions.instagram_oauth import connect_instagram_account

        class Response:
            def __init__(self, payload, url): self.payload, self.url = payload, url
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1):
                body = json.dumps(self.payload).encode()
                return body if size < 0 else body[:size]
            def geturl(self): return self.url

        Path(self.config).write_text(json.dumps({
            "instagram": {"api_version": "v26.0", "access_token": "old-test-token"},
            "shopify": {"stores": [{"domain": "keep.myshopify.com", "admin_access_token": "keep"}]},
        }), encoding="utf-8")
        base = "https://oauth-broker.example"
        state = "s" * 43
        handoff_id = "h" * 43
        poll_secret = "p" * 43
        authorization_url = ("https://www.instagram.com/oauth/authorize?client_id=123456789"
                             "&redirect_uri=https%3A%2F%2Foauth-broker.example%2Fapi%2Finstagram%2Foauth%2Fcallback"
                             "&response_type=code&scope=instagram_business_basic%2Cinstagram_business_manage_insights"
                             f"&state={state}&enable_fb_login=false")
        responses = [
            Response({"authorization_url": authorization_url,
                      "handoff_id": handoff_id, "poll_secret": poll_secret, "expires_in": 90},
                     base + "/api/instagram/oauth/start"),
            Response({"status": "pending"}, base + "/api/instagram/oauth/poll"),
            Response({"status": "completed", "account": {"access_token": "new-test-token", "user_id": "1234567890",
                      "username": "sample", "account_type": "Business", "expires_in": 3600,
                      "scopes": ["instagram_business_basic", "instagram_business_manage_insights"]}},
                     base + "/api/instagram/oauth/poll"),
        ]
        with patch("actions.instagram_oauth.BROKER_BASE_URL", base), \
             patch("actions.instagram_oauth.build_opener") as opener_factory, \
             patch("actions.instagram_oauth.time.sleep") as sleep, \
             patch("actions.instagram_oauth.time.monotonic", side_effect=[0, 0, 3, 4]):
            opener = opener_factory.return_value
            opener.open.side_effect = responses
            opened_urls = []
            result = connect_instagram_account(open_browser=opened_urls.append, poll_interval=2)
        self.assertEqual(result["username"], "sample")
        self.assertEqual(opened_urls, [authorization_url])
        sleep.assert_called_once()
        requests = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual(requests[0].full_url, base + "/api/instagram/oauth/start")
        self.assertEqual(json.loads(requests[1].data), {"handoff_id": handoff_id, "poll_secret": poll_secret})
        self.assertEqual(requests[2].full_url, base + "/api/instagram/oauth/poll")
        saved = json.loads(Path(self.config).read_text(encoding="utf-8"))
        self.assertEqual(saved["instagram"]["username"], "sample")
        self.assertEqual(saved["instagram"]["token_source"], "instagram_login")
        self.assertEqual(saved["instagram"]["api_version"], "v26.0")
        self.assertEqual(saved["shopify"]["stores"][0]["domain"], "keep.myshopify.com")
        status = integration_status()
        self.assertIn("Instagram: bağlı (@sample)", status)
        self.assertNotIn("new-test-token", status)

    def test_instagram_creator_account_type_is_saved_from_broker(self):
        from actions.instagram_oauth import _save_instagram_account
        Path(self.config).write_text(json.dumps({"shopify": {"stores": [{"domain": "keep.myshopify.com"}]}}),
                                     encoding="utf-8")
        result = _save_instagram_account({
            "access_token": "creator-test-token", "user_id": "1234567890", "username": "creator_sample",
            "account_type": "Creator", "expires_at": "2030-01-01T00:00:00Z",
            "scopes": ["instagram_business_basic", "instagram_business_manage_insights"],
        })
        saved = json.loads(Path(self.config).read_text(encoding="utf-8"))
        self.assertEqual(result["username"], "creator_sample")
        self.assertEqual(saved["instagram"]["account_type"], "Creator")
        self.assertEqual(saved["shopify"]["stores"][0]["domain"], "keep.myshopify.com")
        self.assertNotIn("creator-test-token", integration_status())

    def test_instagram_broker_rejects_insecure_urls_without_network(self):
        from actions.instagram_oauth import BROKER_BASE_URL, _validated_base_url, connect_instagram_account
        with patch.dict(os.environ, {"JARVIS_INSTAGRAM_BROKER_URL": "https://evil.example"}):
            self.assertEqual(_validated_base_url(), BROKER_BASE_URL)
        with patch("actions.instagram_oauth.BROKER_BASE_URL", "http://oauth-broker.example"):
            with self.assertRaisesRegex(RuntimeError, "HTTPS"):
                connect_instagram_account()
        with patch("actions.instagram_oauth.BROKER_BASE_URL", "https://oauth-broker.example"):
            with patch("actions.instagram_oauth._post_json", return_value={
                "authorization_url": "https://evil.example/oauth/authorize", "handoff_id": "h",
                "poll_secret": "p", "expires_in": 30}) as post:
                with self.assertRaisesRegex(RuntimeError, "yetkilendirme bağlantısı"):
                    connect_instagram_account(open_browser=lambda _: True)
                post.assert_called_once()

    def test_instagram_broker_rejects_extra_scopes_and_unexpected_callback(self):
        from urllib.parse import urlencode
        from actions.instagram_oauth import _authorization_url
        expected = "https://oauth-broker.example/api/instagram/oauth/callback"
        fields = {
            "client_id": "123456789", "redirect_uri": expected, "response_type": "code",
            "scope": "instagram_business_basic,instagram_business_manage_insights,instagram_business_content_publish",
            "state": "s" * 43, "enable_fb_login": "false",
        }
        url = "https://www.instagram.com/oauth/authorize?" + urlencode(fields)
        with self.assertRaisesRegex(RuntimeError, "izinleri"):
            _authorization_url(url, expected_redirect_uri=expected)
        fields["scope"] = "instagram_business_basic,instagram_business_manage_insights"
        fields["redirect_uri"] = "https://other.example/api/instagram/oauth/callback"
        url = "https://www.instagram.com/oauth/authorize?" + urlencode(fields)
        with self.assertRaisesRegex(RuntimeError, "izinleri"):
            _authorization_url(url, expected_redirect_uri=expected)

    def test_instagram_login_refresh_is_mocked_and_api_errors_are_redacted(self):
        from actions.social_analytics import instagram_report
        now = datetime.now(timezone.utc)
        Path(self.config).write_text(json.dumps({"instagram": {
            "api_version": "v26.0", "user_id": "ig-refresh", "access_token": "old-test-token",
            "token_source": "instagram_login", "token_obtained_at": (now - timedelta(days=2)).isoformat(),
            "expires_at": (now + timedelta(days=3)).isoformat(),
        }}), encoding="utf-8")

        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.payload).encode()

        with patch("actions.social_analytics.urlopen", side_effect=[
            Response({"access_token": "refreshed-test-token", "expires_in": 500000}),
            Response({"data": [{"name": "reach", "values": [{"value": 3}]}]}),
        ]) as mocked:
            result = instagram_report()
        refresh_request, insights_request = [call.args[0] for call in mocked.call_args_list]
        self.assertTrue(refresh_request.full_url.startswith("https://graph.instagram.com/refresh_access_token?"))
        self.assertEqual(insights_request.full_url.split("?", 1)[0],
                         "https://graph.instagram.com/v26.0/ig-refresh/insights")
        self.assertEqual(result["data"][0]["name"], "reach")
        saved = json.loads(Path(self.config).read_text(encoding="utf-8"))
        self.assertEqual(saved["instagram"]["access_token"], "refreshed-test-token")
        self.assertEqual(saved["instagram"]["token_source"], "instagram_login")

        with patch("actions.social_analytics.urlopen", return_value=Response({
            "error": {"message": "old-test-token was rejected", "code": 190}})):
            failed = instagram_report()
        self.assertNotIn("old-test-token", failed["error"])
        self.assertNotIn("refreshed-test-token", failed["error"])

    def test_manual_instagram_token_without_expiry_is_not_refreshed(self):
        Path(self.config).write_text(json.dumps({"instagram": {
            "user_id": "ig-manual", "access_token": "manual-test-token"}}), encoding="utf-8")
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"data":[]}'
        with patch("actions.social_analytics.urlopen", return_value=Response()) as mocked:
            instagram_report()
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(mocked.call_args.args[0].full_url.split("?", 1)[0],
                         "https://graph.instagram.com/v26.0/ig-manual/insights")

    def test_local_content_and_lead_storage(self):
        content = create_content_draft(platform="TikTok", product="Test ürün")
        self.assertTrue(content["content_id"])
        self.assertEqual(len(growth_store.list_content()), 1)
        lead_id = growth_store.save_lead({"organization": "Test Ltd", "stage": "new"})
        self.assertEqual(growth_store.list_leads()[0]["id"], lead_id)
        sale_id = growth_store.save_sale(125, currency="TRY", channel="manual")
        self.assertTrue(sale_id)
        self.assertEqual(growth_store.sales_summary("TRY")["total"], 125)

    def test_brand_profile_local_only(self):
        profile = save_profile({"brand_name": "Deneme", "audience": "genç yetişkinler"})
        self.assertEqual(profile["brand_name"], "Deneme")
        self.assertEqual(load_profile()["audience"], "genç yetişkinler")

    def test_status_never_reveals_tokens(self):
        Path(self.config).write_text(json.dumps({"runway": {"api_key": "DO_NOT_PRINT_SECRET"},
                                                 "minimax": {"api_key": "MINIMAX_HIDDEN_SECRET"}}), encoding="utf-8")
        result = integration_status()
        self.assertNotIn("DO_NOT_PRINT_SECRET", result)
        self.assertNotIn("MINIMAX_HIDDEN_SECRET", result)
        self.assertIn("Runway video: bağlı", result)
        self.assertIn("MiniMax video: bağlı", result)

    def test_status_reports_invalid_config_instead_of_silently_showing_empty(self):
        Path(self.config).write_text('{"shopify": {"stores": [{"domain": "broken"}]}', encoding="utf-8")
        result = integration_status()
        self.assertIn("AYAR DOSYASI HATASI", result)
        self.assertIn("satır 1", result)

    def test_shopify_client_credentials_count_as_connected_without_revealing_secret(self):
        Path(self.config).write_text(json.dumps({
            "shopify": {"stores": [{"name": "magazam", "domain": "magazam.myshopify.com",
                                      "client_id": "CLIENT_ID", "client_secret": "CLIENT_SECRET"}]}
        }), encoding="utf-8")
        result = integration_status()
        self.assertIn("Shopify: 1 bağlantı hazır", result)
        self.assertNotIn("CLIENT_SECRET", result)

    def test_shopify_store_analysis_is_aggregate_read_only_and_exposed(self):
        product_result = {"products": {"pageInfo": {"hasNextPage": True}, "nodes": [
            {"title": "Ürün A", "status": "ACTIVE", "productType": "aksesuar", "variants": {"nodes": [{"price": "30.00"}]}},
            {"title": "Ürün B", "status": "DRAFT", "productType": "aksesuar", "variants": {"nodes": [{"price": "40.00"}]}}]}}
        inventory_result = {"productVariants": {"pageInfo": {"hasNextPage": False}, "nodes": [
            {"title": "Standart", "sku": "SKU-A", "inventoryQuantity": 0, "product": {"title": "Ürün A"}},
            {"title": "Küçük", "sku": "SKU-B", "inventoryQuantity": 3, "product": {"title": "Ürün B"}},
            {"title": "Büyük", "sku": "SKU-C", "inventoryQuantity": 12, "product": {"title": "Ürün C"}}]}}
        order_result = {"orders": {"pageInfo": {"hasNextPage": True}, "nodes": [
            {"createdAt": "2026-10-20T12:00:00Z", "displayFinancialStatus": "PAID",
             "displayFulfillmentStatus": "FULFILLED", "totalPriceSet": {"shopMoney": {"amount": "30.00", "currencyCode": "TRY"}}},
            {"createdAt": "2026-10-21T12:00:00Z", "displayFinancialStatus": "PENDING",
             "displayFulfillmentStatus": "UNFULFILLED", "totalPriceSet": {"shopMoney": {"amount": "12.00", "currencyCode": "TRY"}}},
            {"createdAt": "2026-10-22T12:00:00Z", "displayFinancialStatus": "PARTIALLY_REFUNDED",
             "displayFulfillmentStatus": "PARTIALLY_FULFILLED", "totalPriceSet": {"shopMoney": {"amount": "8.00", "currencyCode": "TRY"}}},
        ]}}
        with patch.dict(os.environ, {"JARVIS_SHOPIFY_REPORT_DIR": str(Path(self.tmp.name) / "shopify_reports")}), \
             patch("actions.shopify_manager._resolve_store", return_value={"name": "Test mağaza", "domain": "test.myshopify.com"}), \
             patch("actions.shopify_manager._graphql", side_effect=[product_result, inventory_result, order_result]) as graphql:
            report = shopify_manager.analyze_shopify_store("Test")

        self.assertTrue(report["read_only"])
        self.assertEqual(report["sample_limits"], {"products": 10, "inventory_variants": 20, "recent_orders": 20})
        self.assertEqual(report["products"]["status_counts"], {"ACTIVE": 1, "DRAFT": 1})
        self.assertEqual(report["products"]["items"][0]["title"], "Ürün A")
        self.assertEqual(report["inventory"]["out_of_stock_count"], 1)
        self.assertEqual(report["inventory"]["low_stock_1_to_5_count"], 1)
        self.assertEqual(report["inventory"]["alerts"][0]["sku"], "SKU-A")
        self.assertEqual(report["orders"]["financial_status_counts"]["PENDING"], 1)
        self.assertEqual(report["orders"]["fulfillment_status_counts"]["UNFULFILLED"], 1)
        self.assertEqual(report["orders"]["paid_order_count"], 1)
        self.assertEqual(report["orders"]["paid_order_total_by_currency"], {"TRY": 30.0})
        self.assertEqual(report["orders"]["sample_order_total_by_currency"], {"TRY": 50.0})
        self.assertTrue(report["more_records_available"]["products"])
        self.assertIn("net gelir", report["limitations"])
        report_path = Path(report["report_path"])
        self.assertTrue(report_path.is_file())
        self.assertEqual(report_path.suffix, ".md")
        document = report_path.read_text(encoding="utf-8")
        self.assertIn("## Önerilen sonraki adımlar", document)
        self.assertIn("### Teslimat durumu", document)
        self.assertIn("Ürün A", document)
        self.assertIn("SKU-A", document)
        self.assertNotIn("order_id", document.casefold())
        self.assertNotIn("trackinginfo", document.casefold())
        for call in graphql.call_args_list:
            query = call.args[1].casefold()
            for omitted_field in ("trackinginfo", "email", "customer", "orderid"):
                self.assertNotIn(omitted_field, query)

        tool = next(item for item in growth_tool_defs.GROWTH_TOOL_DECLARATIONS if item["name"] == "shopify_manager")
        self.assertIn("analyze_store", tool["parameters"]["properties"]["action"]["enum"])
        with patch("actions.shopify_manager.analyze_shopify_store", return_value={"read_only": True}):
            dispatched = json.loads(shopify_manager.run_shopify_manager({"action": "analyze_store", "store": "Test"}))
        self.assertTrue(dispatched["read_only"])

    def test_meta_report_calculations(self):
        payload = {"data": [{"id": "123", "name": "Kampanya", "status": "ACTIVE", "daily_budget": "5000",
                             "insights": {"data": [{"spend": "20", "impressions": "1000", "clicks": "40",
                                 "actions": [{"action_type": "purchase", "value": "2"}],
                                 "action_values": [{"action_type": "purchase", "value": "50"}]}]}}]}
        row = summarize_meta_campaigns(payload)[0]
        self.assertEqual(row["roas"], 2.5)
        self.assertEqual(row["purchase_cpa"], 10)

    def test_ad_copy_is_a_draft(self):
        copy = create_ad_copy(platform="Instagram", product="Test", audience="bahçıvanlar")
        self.assertEqual(len(copy["hooks"]), 3)
        self.assertIn("taslaktır", copy["review_note"])

    def test_meta_campaign_action_needs_exact_confirmation(self):
        Path(self.config).write_text(json.dumps({"meta_ads": {
            "ad_account_id": "12345", "access_token": "META_SECRET", "currency": "TRY",
            "minor_unit_multiplier": 100,
        }}), encoding="utf-8")

        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.payload).encode()

        with patch("actions.marketing_ai.urlopen", side_effect=[
            Response({"id": "456", "name": "Test campaign", "status": "ACTIVE", "account_id": "12345"}),
            Response({"success": True}),
        ]) as mocked:
            proposal = propose_meta_action("pause", "456")
            denied = confirm_meta_action(proposal["proposal_id"], "EVET")
            self.assertIn("ONAYLIYORUM", denied)
            self.assertEqual(mocked.call_count, 1)
            done = confirm_meta_action(proposal["proposal_id"], "ONAYLIYORUM")
            self.assertIn("tamamlandı", done)
            self.assertEqual(mocked.call_count, 2)
            request = mocked.call_args.args[0]
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(headers["authorization"], "Bearer META_SECRET")
            self.assertNotIn("META_SECRET", request.data.decode())

    def test_autonomous_business_plan_is_local_and_does_not_publish(self):
        result = json.loads(run_autonomous_business({
            "mode": "plan", "product": "Test ürün", "sale_price": 100, "product_cost": 40,
        }))
        self.assertEqual(result["mode"], "plan")
        self.assertEqual(result["steps"][1]["name"], "unit_economics")
        self.assertNotIn("shopify_publish", {step["name"] for step in result["steps"]})

    def test_shopify_client_credentials_exchange_is_local_and_redacted(self):
        shopify_manager._TOKEN_CACHE.clear()
        store = {
            "domain": "test.myshopify.com",
            "client_id": "client-id",
            "client_secret": "client-secret",
        }

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"access_token":"temporary-token","expires_in":86399}'

        with patch("actions.shopify_manager.urlopen", return_value=Response()) as mocked:
            token = shopify_manager._access_token(store)
            self.assertEqual(token, "temporary-token")
            request = mocked.call_args.args[0]
            self.assertEqual(request.full_url, "https://test.myshopify.com/admin/oauth/access_token")
            self.assertNotIn("client-secret", request.full_url)
            self.assertIn(b"grant_type=client_credentials", request.data)

    def test_shopify_product_draft_adds_photo_and_external_video_media(self):
        product_response = {"productCreate": {"product": {
            "id": "gid://shopify/Product/1", "title": "Deneme ürün", "status": "DRAFT",
            "variants": {"nodes": [{"id": "gid://shopify/ProductVariant/1", "price": "0.00"}]},
            "media": {"nodes": [{"id": "gid://shopify/MediaImage/1", "mediaContentType": "IMAGE"},
                                  {"id": "gid://shopify/ExternalVideo/2", "mediaContentType": "EXTERNAL_VIDEO"}]},
        }, "userErrors": []}}
        with patch("actions.shopify_manager._resolve_store", return_value={"name": "Test", "domain": "test.myshopify.com"}), \
             patch("actions.shopify_manager._graphql", return_value=product_response) as graphql:
            result = shopify_manager.create_product_draft(
                store_selector="Test", title="Deneme ürün",
                image_urls=["https://cdn.example.com/product.jpg"],
                video_urls=["https://youtu.be/example123"],
            )
        variables = graphql.call_args.args[2]
        self.assertEqual(result["status"], "DRAFT")
        self.assertEqual(len(result["media"]), 2)
        self.assertEqual([item["mediaContentType"] for item in variables["media"]], ["IMAGE", "EXTERNAL_VIDEO"])
        self.assertEqual(variables["media"][0]["originalSource"], "https://cdn.example.com/product.jpg")
        self.assertIn("media: $media", graphql.call_args.args[1])

    def test_shopify_advanced_page_builds_motion_responsive_media_draft(self):
        with patch("actions.shopify_manager.create_store_page", return_value={"status": "created"}) as create_page:
            result = shopify_manager.create_advanced_landing_page(
                store_selector="Test", title="Deneme ürün", headline="Öne çıkan özellik",
                image_urls=["https://cdn.example.com/one.jpg", "https://cdn.example.com/two.jpg"],
                video_urls=["https://cdn.example.com/demo.mp4"], motion_style="float",
                confirmation_phrase="ONAYLIYORUM",
            )
        body = create_page.call_args.kwargs["body"]
        self.assertIn("jarvis-motion-float", body)
        self.assertIn("jarvis-gallery-grid", body)
        self.assertIn("controls playsinline", body)
        self.assertIn("prefers-reduced-motion:reduce", body)
        self.assertFalse(create_page.call_args.kwargs["publish"])
        self.assertIn("float hareket efekti", " ".join(result["design"]))

    def test_shopify_media_rejects_unsafe_urls_and_needs_exact_page_confirmation(self):
        with patch("actions.shopify_manager.create_store_page") as create_page:
            denied = shopify_manager.create_advanced_landing_page(
                store_selector="Test", title="Deneme", headline="Mesaj",
                image_urls=["https://cdn.example.com/photo.jpg"], confirmation_phrase="EVET",
            )
        self.assertEqual(denied["status"], "not_created")
        create_page.assert_not_called()
        with self.assertRaises(ValueError):
            shopify_manager.create_advanced_landing_page(
                store_selector="Test", title="Deneme", headline="Mesaj",
                image_urls=["javascript:alert(1)"], confirmation_phrase="ONAYLIYORUM",
            )

    def test_shopify_theme_draft_duplicates_main_and_edits_only_unpublished_copy(self):
        responses = [
            {"themes": {"nodes": [{"id": "gid://shopify/OnlineStoreTheme/123", "name": "Current", "role": "MAIN"}]}},
            {"theme": {"files": {"nodes": [{"filename": "templates/index.json",
                                               "body": {"content": json.dumps({"sections": {"existing": {"type": "existing-section"}}, "order": ["existing"]})}}]} }},
            {"themeDuplicate": {"newTheme": {"id": "gid://shopify/OnlineStoreTheme/456", "name": "Jarwis - Test", "role": "UNPUBLISHED"}, "userErrors": []}},
            {"themeFilesUpsert": {"upsertedThemeFiles": [{"filename": "sections/jarwis-home-showcase.liquid"},
                                                            {"filename": "templates/index.json"}],
                                   "job": {"id": "gid://shopify/Job/789"}, "userErrors": []}},
        ]
        with patch("actions.shopify_manager._resolve_store", return_value={"name": "Test", "domain": "test.myshopify.com"}), \
             patch("actions.shopify_manager._graphql", side_effect=responses) as graphql:
            result = shopify_manager.create_unpublished_theme(
                store_selector="Test", title="Test", headline="Öne çıkan ürün", body="Ürün açıklaması",
                button_url="/collections/all", image_urls=["https://cdn.example.com/photo.jpg"],
                video_urls=["https://cdn.example.com/video.mp4"], motion_style="float",
                confirmation_phrase="ONAYLIYORUM",
            )
        self.assertEqual(result["status"], "theme_update_processing")
        self.assertEqual(result["theme"]["role"], "UNPUBLISHED")
        self.assertEqual(result["source_theme"]["role"], "MAIN")
        self.assertIn("/admin/themes/456/editor", result["preview_url"])
        duplicate_variables = graphql.call_args_list[2].args[2]
        self.assertEqual(duplicate_variables["id"], "gid://shopify/OnlineStoreTheme/123")
        files_variables = graphql.call_args_list[3].args[2]
        template = json.loads(next(item["body"]["value"] for item in files_variables["files"]
                                   if item["filename"] == "templates/index.json"))
        self.assertEqual(template["sections"]["jarwis_home_hero"]["settings"]["motion_style"], "float")
        self.assertEqual(len(template["sections"]["jarwis_home_hero"]["blocks"]), 2)
        self.assertEqual(template["order"], ["jarwis_home_hero", "existing"])
        self.assertIn("existing", template["sections"])
        section_file = next(item["body"]["value"] for item in files_variables["files"]
                            if item["filename"] == "sections/jarwis-home-showcase.liquid")
        self.assertIn("prefers-reduced-motion:reduce", section_file)
        schema_json = json.loads(section_file.split("{% schema %}", 1)[1].split("{% endschema %}", 1)[0])
        self.assertEqual(schema_json["max_blocks"], 16)
        self.assertTrue(all("themePublish" not in call.args[1] for call in graphql.call_args_list))

    def test_shopify_theme_draft_requires_confirmation_and_reports_exemption_gate(self):
        with patch("actions.shopify_manager._resolve_store") as resolve, \
             patch("actions.shopify_manager._graphql") as graphql:
            denied = shopify_manager.create_unpublished_theme(
                store_selector="Test", title="Test", headline="Başlık", confirmation_phrase="EVET")
            resolve.assert_not_called()
            graphql.assert_not_called()
        self.assertEqual(denied["status"], "not_created")
        with patch("actions.shopify_manager._resolve_store", return_value={"name": "Test", "domain": "test.myshopify.com"}), \
             patch("actions.shopify_manager._graphql", side_effect=[
                 {"themes": {"nodes": [{"id": "gid://shopify/OnlineStoreTheme/123", "name": "Current", "role": "MAIN"}]}},
                 {"theme": {"files": {"nodes": [{"filename": "templates/index.json",
                                                    "body": {"content": json.dumps({"sections": {}, "order": []})}}]} }},
                 RuntimeError("Shopify GraphQL: access denied; requires write_themes and an exemption"),
             ]) as graphql:
            blocked = shopify_manager.create_unpublished_theme(
                store_selector="Test", title="Test", headline="Başlık", confirmation_phrase="ONAYLIYORUM")
        self.assertEqual(blocked["status"], "theme_write_blocked")
        self.assertEqual(graphql.call_count, 3)

    def test_shopify_theme_draft_stops_before_copy_for_legacy_theme(self):
        with patch("actions.shopify_manager._resolve_store", return_value={"name": "Test", "domain": "test.myshopify.com"}), \
             patch("actions.shopify_manager._graphql", side_effect=[
                 {"themes": {"nodes": [{"id": "gid://shopify/OnlineStoreTheme/123", "name": "Legacy", "role": "MAIN"}]}},
                 {"theme": {"files": {"nodes": []}}},
             ]) as graphql:
            result = shopify_manager.create_unpublished_theme(
                store_selector="Test", title="Test", headline="Başlık", confirmation_phrase="ONAYLIYORUM")
        self.assertEqual(result["status"], "unsupported_theme_structure")
        self.assertEqual(graphql.call_count, 2)


if __name__ == "__main__":
    unittest.main()
