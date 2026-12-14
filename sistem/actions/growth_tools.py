"""Shared dispatch for the optional JARVIS growth tools."""
from __future__ import annotations

from typing import Any

from actions.business_integrations import integration_status
from actions.brand_profile import run_brand_profile
from actions.product_research import run_product_research
from actions.shopify_manager import run_shopify_manager
from actions.marketing_ai import run_marketing_ai
from actions.social_analytics import run_social_report
from actions.content_creator import run_content_creator
from actions.lead_generation import run_lead_generation
from actions.finance_coach import run_finance_coach
from actions.ai_panel import run_ai_panel
from actions.autonomous_business import run_autonomous_business
from actions.unity_builder import run_unity_builder
from actions.creator_pipeline import run_creator_pipeline
from actions.halal_policy import run_halal_screen

GROWTH_TOOL_NAMES = {
    "growth_status", "brand_profile", "product_research", "shopify_manager",
    "marketing_ai", "content_creator", "lead_generation",
    "finance_coach", "ai_panel", "unity_builder", "creator_pipeline",
    "autonomous_business", "halal_screen",
}


def execute_growth_tool(name: str, args: dict[str, Any] | None = None) -> str:
    args = args or {}
    if name == "growth_status":
        return integration_status()
    if name == "autonomous_business":
        return run_autonomous_business(args)
    if name == "unity_builder":
        return run_unity_builder(args)
    if name == "creator_pipeline":
        return run_creator_pipeline(args)
    if name == "brand_profile":
        return run_brand_profile(args)
    if name == "halal_screen":
        return run_halal_screen(args)
    if name == "marketing_ai" and str(args.get("action", "")).lower() == "social_report":
        return run_social_report(str(args.get("platform", "")), int(args.get("limit", 10) or 10))
    handlers = {
        "product_research": run_product_research,
        "shopify_manager": run_shopify_manager,
        "marketing_ai": run_marketing_ai,
        "content_creator": run_content_creator,
        "lead_generation": run_lead_generation,
        "finance_coach": run_finance_coach,
        "ai_panel": run_ai_panel,
    }
    handler = handlers.get(name)
    if handler is None:
        return f"Bilinmeyen büyüme aracı: {name}"
    return str(handler(args))
