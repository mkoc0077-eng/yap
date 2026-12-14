from __future__ import annotations

import json
import sys
from pathlib import Path

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.halal_policy import run_halal_screen, screen_business_text


def test_obvious_gambling_offer_is_blocked():
    result = screen_business_text(product="Online casino bonusu")
    assert result["status"] == "blocked"
    assert result["risk_level"] == "high"
    assert any(item["category"] == "kumar" for item in result["matches"])


def test_ambiguous_finance_product_requires_review():
    result = screen_business_text(niche="kripto yatırım danışmanlığı")
    assert result["status"] == "review"
    assert result["risk_level"] == "medium"


def test_clean_business_is_not_presented_as_religious_certification():
    result = screen_business_text(product="Defter ve planlayıcı", description="Kırtasiye ürünü")
    assert result["status"] == "screened_ok"
    assert "nihai dini hüküm" in result["disclaimer"]


def test_tool_returns_json_and_rejects_empty_input():
    payload = json.loads(run_halal_screen({"product": ""}))
    assert payload["status"] == "insufficient_information"
