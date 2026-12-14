"""Local finance and online-income planning tools for JARVIS.

This module is deliberately analytical: it never connects to a broker, bank,
exchange, wallet, or payment processor and never submits a transaction.
"""
from __future__ import annotations

from typing import Any

from actions.whisper_finance import record_finance_request, workspace_status


def _money(value: Any, field: str) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{field} sayısal olmalı.") from None
    if number < 0:
        raise ValueError(f"{field} negatif olamaz.")
    return round(number, 2)


def budget_summary(
    *,
    income: float = 0,
    fixed_costs: float = 0,
    variable_costs: float = 0,
    debt_payments: float = 0,
    savings_target: float = 0,
    currency: str = "TRY",
) -> dict[str, Any]:
    """Summarize a user-provided monthly budget without financial execution."""
    income = _money(income, "income")
    fixed_costs = _money(fixed_costs, "fixed_costs")
    variable_costs = _money(variable_costs, "variable_costs")
    debt_payments = _money(debt_payments, "debt_payments")
    savings_target = _money(savings_target, "savings_target")
    total_costs = round(fixed_costs + variable_costs + debt_payments, 2)
    free_cash = round(income - total_costs, 2)
    after_savings = round(free_cash - savings_target, 2)
    savings_rate = round((savings_target / income) * 100, 2) if income else 0
    if after_savings < 0:
        assessment = "hedef bütçeyi aşıyor"
    elif free_cash <= 0:
        assessment = "aylık nakit akışı negatif veya sıfır"
    else:
        assessment = "aylık plan pozitif"
    return {
        "currency": (currency or "TRY").upper(),
        "monthly_income": income,
        "total_costs": total_costs,
        "free_cash_before_savings": free_cash,
        "savings_target": savings_target,
        "cash_after_savings": after_savings,
        "savings_rate_percent": savings_rate,
        "assessment": assessment,
        "note": "Bu hesap planlama amaçlıdır; finansal işlem veya yatırım emri değildir.",
    }


def income_plan(
    *,
    target_monthly_income: float,
    current_monthly_income: float = 0,
    available_hours_per_week: float = 0,
    starting_budget: float = 0,
    currency: str = "TRY",
) -> dict[str, Any]:
    """Create a conservative online-income planning brief."""
    target = _money(target_monthly_income, "target_monthly_income")
    current = _money(current_monthly_income, "current_monthly_income")
    hours = _money(available_hours_per_week, "available_hours_per_week")
    budget = _money(starting_budget, "starting_budget")
    gap = round(max(target - current, 0), 2)
    ideas = [
        {"model": "Ürün odaklı e-ticaret", "first_step": "Ürün maliyeti, kargo ve reklamla birim ekonomi hesabı", "cost": "düşük-orta"},
        {"model": "İçerik ve UGC hizmeti", "first_step": "3 örnek video ve net hizmet paketi hazırlama", "cost": "düşük"},
        {"model": "Dijital ürün veya danışmanlık", "first_step": "Tek bir problemi çözen teklif ve satış sayfası taslağı", "cost": "düşük"},
        {"model": "B2B lead ve ortaklık", "first_step": "Hedef müşteri listesi ve kişiselleştirilmiş mesaj taslağı", "cost": "düşük"},
    ]
    return {
        "currency": (currency or "TRY").upper(),
        "target_monthly_income": target,
        "current_monthly_income": current,
        "monthly_gap": gap,
        "available_hours_per_week": hours,
        "starting_budget": budget,
        "recommended_sequence": [
            "Önce ücretsiz/yerel doğrulama ve teklif taslağı",
            "Sonra küçük bütçeli test ve ölçüm",
            "Kârlılık kanıtlanmadan ölçekleme yapma",
        ],
        "ideas": ideas,
        "risk_note": "Gelir garantisi yoktur; vergi, hukuk ve yatırım kararları için yetkili uzman desteği gerekir.",
    }


def campaign_roi(*, revenue: float, ad_spend: float, other_costs: float = 0, currency: str = "TRY") -> dict[str, Any]:
    """Calculate simple campaign economics from user-provided figures."""
    revenue = _money(revenue, "revenue")
    ad_spend = _money(ad_spend, "ad_spend")
    other_costs = _money(other_costs, "other_costs")
    total_cost = round(ad_spend + other_costs, 2)
    profit = round(revenue - total_cost, 2)
    roas = round(revenue / ad_spend, 2) if ad_spend else None
    margin = round((profit / revenue) * 100, 2) if revenue else None
    return {
        "currency": (currency or "TRY").upper(),
        "revenue": revenue,
        "total_cost": total_cost,
        "estimated_profit": profit,
        "roas": roas,
        "estimated_margin_percent": margin,
        "assessment": "pozitif" if profit > 0 else "negatif veya başa baş",
        "note": "ROAS tek başına net kâr değildir; diğer maliyetler eksikse sonuç eksik kalır.",
    }


def run_finance_coach(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "status") or "status").lower()
    if action == "budget":
        result = budget_summary(
            income=args.get("income", 0), fixed_costs=args.get("fixed_costs", 0),
            variable_costs=args.get("variable_costs", 0), debt_payments=args.get("debt_payments", 0),
            savings_target=args.get("savings_target", 0), currency=args.get("currency", "TRY"),
        )
        record_finance_request(action, args, result)
        return {**result, "workspace": "Golden Whisper Finance", "storage": "local_only"}
    if action in {"income_plan", "online_income"}:
        result = income_plan(
            target_monthly_income=args.get("target_monthly_income", 0),
            current_monthly_income=args.get("current_monthly_income", 0),
            available_hours_per_week=args.get("available_hours_per_week", 0),
            starting_budget=args.get("starting_budget", 0), currency=args.get("currency", "TRY"),
        )
        record_finance_request(action, args, result)
        return {**result, "workspace": "Golden Whisper Finance", "storage": "local_only"}
    if action in {"roi", "campaign_roi"}:
        result = campaign_roi(
            revenue=args.get("revenue", 0), ad_spend=args.get("ad_spend", 0),
            other_costs=args.get("other_costs", 0), currency=args.get("currency", "TRY"),
        )
        record_finance_request(action, args, result)
        return {**result, "workspace": "Golden Whisper Finance", "storage": "local_only"}
    if action == "status":
        return {
            "available": ["budget", "income_plan", "campaign_roi"],
            "mode": "local analytical planning",
            "transactions": False,
            **workspace_status(),
            "note": "Banka, broker, borsa, cüzdan veya ödeme hesabına erişim yok.",
        }
    return {"error": "finance_coach action budget | income_plan | campaign_roi | status olmalı."}
