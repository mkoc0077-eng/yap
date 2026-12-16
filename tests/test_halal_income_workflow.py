import tempfile
import unittest
from pathlib import Path

import plugins.halal_income as plugin


class HalalIncomeWorkflowTests(unittest.TestCase):
    def test_client_request_draft_and_user_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            old = plugin.STATE_FILE
            plugin.STATE_FILE = Path(directory) / "state.json"
            try:
                created = plugin.run({"action": "onboard_client", "client_name": "Demo Müşteri"})
                self.assertIn("Müşteri kaydedildi", created)
                client_id = plugin._load()["clients"][0]["id"]

                plugin.run({
                    "action": "intake_request",
                    "client_id": client_id,
                    "request": "E-ticaret ürün açıklamalarını düzenle",
                })
                request_id = plugin._load()["requests"][0]["id"]
                plugin.run({"action": "draft_delivery", "request_id": request_id})
                draft = plugin._load()["drafts"][0]

                self.assertEqual(draft["status"], "awaiting_user_review")
                self.assertIn("TASLAK", draft["text"])
                self.assertIn(
                    "kendisi yapmaz",
                    plugin.run({"action": "delivery_status", "draft_id": draft["id"]}),
                )

                plugin.run({"action": "approve_delivery", "draft_id": draft["id"]})
                self.assertEqual(plugin._load()["drafts"][0]["status"], "ready_to_send")
            finally:
                plugin.STATE_FILE = old

    def test_blocked_request_is_not_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            old = plugin.STATE_FILE
            plugin.STATE_FILE = Path(directory) / "state.json"
            try:
                plugin.run({"action": "onboard_client", "client_name": "Riskli İş"})
                client_id = plugin._load()["clients"][0]["id"]
                result = plugin.run({
                    "action": "intake_request",
                    "client_id": client_id,
                    "request": "sahte yorum ve bahis tanıtımı",
                })
                self.assertIn("Uygun değil", result)
                self.assertEqual(plugin._load()["requests"], [])
            finally:
                plugin.STATE_FILE = old


if __name__ == "__main__":
    unittest.main()
