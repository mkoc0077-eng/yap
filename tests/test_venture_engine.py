import unittest

from core.venture_engine import (
    action_requires_approval,
    build_plan,
    evaluate_opportunity,
)


class VentureEngineTests(unittest.TestCase):
    def test_blocked_categories_never_create_executable_plan(self):
        evaluation = evaluate_opportunity(
            name="Hızlı bahis uygulaması",
            description="casino ve bahis geliri",
            revenue_model="komisyon",
            involves_gambling=True,
        )
        self.assertEqual(evaluation.status, "blocked")
        self.assertEqual(evaluation.score, 0)
        self.assertIn("bahis", evaluation.blocked_terms)

    def test_unclear_opportunity_requires_review(self):
        evaluation = evaluate_opportunity(
            name="Dijital hizmet",
            description="KOBİ'lere otomasyon desteği",
            has_real_product_or_service=None,
            regulated_or_unclear=True,
        )
        self.assertEqual(evaluation.status, "review_required")
        self.assertTrue(evaluation.required_reviews)

    def test_plan_is_read_only_until_explicit_approval(self):
        evaluation = evaluate_opportunity(
            name="Ürün araştırma hizmeti",
            description="Kaynaklı pazar ve rakip analizi",
            revenue_model="açık ücretli danışmanlık",
            has_real_product_or_service=True,
        )
        plan = build_plan(
            venture_id="v-demo",
            name="Demo",
            objective="Bir pilot teklif hazırla",
            evaluation=evaluation,
            budget_limit=25,
        )
        steps = {step.id: step for step in plan.steps}
        self.assertFalse(steps["research"].requires_approval)
        self.assertFalse(steps["draft"].requires_approval)
        self.assertTrue(steps["approval"].requires_approval)
        self.assertTrue(steps["pilot"].requires_approval)
        self.assertEqual(steps["pilot"].max_cost, 25.0)

    def test_sensitive_actions_are_approval_gated(self):
        for action in ("publish", "spend_money", "create_account", "send_message"):
            self.assertTrue(action_requires_approval(action))
        self.assertFalse(action_requires_approval("read_only_research"))


if __name__ == "__main__":
    unittest.main()
