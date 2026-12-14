from __future__ import annotations

import sys
import unittest
from pathlib import Path

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.research_status import (
    AGENT_TOOL_TIMEOUT_SECONDS,
    RESEARCH_AGENT_TIMEOUT_SECONDS,
    agent_tool_timeout,
    is_confirmed_research,
    is_research_tool,
    research_status_notice,
)


class ResearchStatusTests(unittest.TestCase):
    def test_only_approved_research_gets_extended_agent_timeout(self):
        approved = {
            "action": "research_opportunities",
            "confirmation_phrase": "ONAYLIYORUM",
        }
        preview = {"action": "research_opportunities"}
        self.assertTrue(is_research_tool("lead_generation", approved))
        self.assertTrue(is_confirmed_research("lead_generation", approved))
        self.assertEqual(agent_tool_timeout("lead_generation", approved),
                         RESEARCH_AGENT_TIMEOUT_SECONDS)
        self.assertEqual(agent_tool_timeout("lead_generation", preview),
                         AGENT_TOOL_TIMEOUT_SECONDS)
        self.assertEqual(agent_tool_timeout("gmail_search", approved),
                         AGENT_TOOL_TIMEOUT_SECONDS)

    def test_result_notice_distinguishes_preview_from_started_research(self):
        notice = research_status_notice('{"status":"confirmation_required"}')
        self.assertIn("henüz başlamadı", notice)
        self.assertIn("onay", notice)

    def test_completed_and_failed_research_have_clear_status(self):
        completed = research_status_notice('{"status":"research_complete"}')
        failed = research_status_notice(
            '{"status":"research_failed","error_category":"timeout","api_code":"504",'
            '"message":"private raw text should not be shown"}'
        )
        self.assertIn("tamamlandı", completed)
        self.assertIn("timeout", failed)
        self.assertIn("504", failed)
        self.assertNotIn("private raw text", failed)

    def test_free_provider_failure_does_not_claim_google_fallback(self):
        notice = research_status_notice('{"status":"free_search_unavailable","api_code":"429"}')
        self.assertIn("ücretli/Google aramasına otomatik geçilmedi", notice)
        self.assertIn("429", notice)

    def test_free_provider_success_names_the_used_sources(self):
        notice = research_status_notice(
            '{"status":"research_complete","search_provider":"free",'
            '"report_path":"C:/Jarvis/research_reports/report.md",'
            '"search_warnings":["DDGS yedeği kullanıldı."]}'
        )
        self.assertIn("Tavily anahtarsız araması tamamlandı", notice)
        self.assertIn("Google Search grounding", notice)
        self.assertIn("Markdown raporu dosyaya kaydedildi", notice)
        self.assertIn("DDGS yedeği kullanıldı", notice)

    def test_unstructured_timeout_is_not_reported_as_success(self):
        notice = research_status_notice("Araç zaman aşımına uğradı")
        self.assertIn("doğrulanamadı", notice)

    def test_agent_unavailable_and_research_timeout_are_explicit_failures(self):
        offline = research_status_notice("Bilgisayar bağlı değil — ajan gerekli")
        timed_out = research_status_notice("Araştırma 150 saniyede tamamlanmadı; sonuç yok")
        self.assertIn("başlamadı", offline)
        self.assertIn("tamamlandı sayılmıyor", timed_out)


if __name__ == "__main__":
    unittest.main()
