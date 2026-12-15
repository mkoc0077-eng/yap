"""Safe, approval-aware venture planning primitives for JARVIS.

This module deliberately plans and evaluates work; it does not spend money,
create accounts, publish listings, contact customers, or claim a religious
ruling. Callers can persist the returned JSON inside TaskEngine ``extra``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re
from typing import Any


BLOCKED_TERMS = frozenset(
    {
        "kumar",
        "bahis",
        "casino",
        "faiz",
        "tefecilik",
        "alkol",
        "uyuşturucu",
        "domuz",
        "pork",
        "adult",
        "porn",
        "silah",
        "sahte yorum",
        "sahte belge",
        "pirat",
        "korsan",
        "phishing",
        "dolandırıcılık",
        "spam",
    }
)

APPROVAL_ACTIONS = frozenset(
    {
        "create_account",
        "login",
        "spend_money",
        "purchase",
        "publish",
        "send_message",
        "send_email",
        "change_price",
        "accept_contract",
        "collect_payment",
        "delete_data",
        "share_personal_data",
    }
)


@dataclass(frozen=True)
class VentureStep:
    id: str
    title: str
    kind: str
    action: str
    requires_approval: bool
    reversible: bool = True
    max_cost: float = 0.0
    success_condition: str = ""
    stop_condition: str = ""


@dataclass(frozen=True)
class VentureEvaluation:
    status: str
    score: int
    reasons: list[str] = field(default_factory=list)
    required_reviews: list[str] = field(default_factory=list)
    blocked_terms: list[str] = field(default_factory=list)
    evaluated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VenturePlan:
    id: str
    name: str
    objective: str
    evaluation: VentureEvaluation
    budget_limit: float
    time_limit_minutes: int
    max_attempts: int
    steps: list[VentureStep]
    kill_switch: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "objective": self.objective,
            "evaluation": self.evaluation.to_dict(),
            "budget_limit": self.budget_limit,
            "time_limit_minutes": self.time_limit_minutes,
            "max_attempts": self.max_attempts,
            "steps": [asdict(step) for step in self.steps],
            "kill_switch": self.kill_switch,
            "created_at": self.created_at,
        }


def _clean(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def evaluate_opportunity(
    *,
    name: str,
    description: str,
    revenue_model: str = "",
    has_real_product_or_service: bool | None = None,
    involves_interest: bool = False,
    involves_gambling: bool = False,
    involves_deception: bool = False,
    regulated_or_unclear: bool = False,
) -> VentureEvaluation:
    """Return a screening result, never a fatwa or legal conclusion."""
    text = _clean(" ".join((name, description, revenue_model)))
    found = sorted(term for term in BLOCKED_TERMS if term in text)
    reasons: list[str] = []
    reviews: list[str] = []

    if found or involves_interest or involves_gambling or involves_deception:
        if found:
            reasons.append("Yasak/riskli görünen terim bulundu: " + ", ".join(found))
        if involves_interest:
            reasons.append("Faiz/riba göstergesi işaretlendi.")
        if involves_gambling:
            reasons.append("Kumar veya bahis göstergesi işaretlendi.")
        if involves_deception:
            reasons.append("Aldatma veya yanıltma göstergesi işaretlendi.")
        return VentureEvaluation(
            status="blocked",
            score=0,
            reasons=reasons,
            blocked_terms=found,
            evaluated_at=_now(),
        )

    score = 50
    if has_real_product_or_service is True:
        score += 25
        reasons.append("Gerçek ve tanımlanabilir ürün/hizmet beyan edildi.")
    elif has_real_product_or_service is False:
        score -= 25
        reasons.append("Gerçek ürün/hizmet bağı belirsiz veya bulunmuyor.")
        reviews.append("Ürün/hizmet, teslim ve sahiplik yapısı açıklanmalı.")
    else:
        reviews.append("Ürün/hizmetin gerçekliği ve teslim biçimi doğrulanmalı.")

    if regulated_or_unclear:
        score -= 10
        reviews.append("Yerel hukuk, vergi veya lisans gereklilikleri uzmanla incelenmeli.")
    if not revenue_model.strip():
        score -= 10
        reviews.append("Gelir modeli ve müşteriye sunulan değer açıkça yazılmalı.")

    status = "review_required" if reviews else "screened"
    reasons.append("Bu sonuç yalnızca otomatik ön değerlendirmedir.")
    return VentureEvaluation(
        status=status,
        score=max(0, min(100, score)),
        reasons=reasons,
        required_reviews=reviews,
        evaluated_at=_now(),
    )


def build_plan(
    *,
    venture_id: str,
    name: str,
    objective: str,
    evaluation: VentureEvaluation,
    budget_limit: float = 0.0,
    time_limit_minutes: int = 120,
    max_attempts: int = 3,
) -> VenturePlan:
    """Build a read-only-first plan with explicit approval gates."""
    budget = max(0.0, float(budget_limit))
    steps = [
        VentureStep(
            "research",
            "Pazar, rakip, fiyat ve talep araştırması",
            "research",
            "read_only_research",
            False,
            True,
            0.0,
            "Kaynaklı araştırma raporu ve belirsizlik listesi üretildi.",
            "Kaynaklar yetersizse veya veri güvenilmezse dur.",
        ),
        VentureStep(
            "compliance",
            "Ürün, teslim, iade, vergi ve platform kuralı kontrolü",
            "review",
            "compliance_check",
            False,
            True,
            0.0,
            "Eksik alanlar ve uzman inceleme gerektiren maddeler listelendi.",
            "Hukuki veya dini risk çözülmezse dur.",
        ),
        VentureStep(
            "draft",
            "Ürün/ilan/hizmet teklifi ve müşteri personası taslağı",
            "draft",
            "create_draft",
            False,
            True,
            0.0,
            "Kullanıcı incelemesine hazır taslak üretildi.",
            "Yanıltıcı iddia, telif ihlali veya belirsiz fiyat varsa dur.",
        ),
        VentureStep(
            "approval",
            "Dış dünyaya çıkış için kullanıcı onayı",
            "approval",
            "request_user_approval",
            True,
            True,
            0.0,
            "Telefon veya PC üzerinden tek kullanımlık onay alındı.",
            "Onay süresi dolarsa planı beklemeye al.",
        ),
        VentureStep(
            "pilot",
            "Küçük ve ölçülebilir pilot uygulama",
            "execution",
            "publish_or_contact",
            True,
            False,
            budget,
            "Önceden tanımlanan ölçüm eşiği kaydedildi.",
            "Bütçe, süre, zarar veya şikâyet eşiği aşılırsa kill-switch uygula.",
        ),
        VentureStep(
            "report",
            "Sonuç, maliyet, gelir ve sonraki karar raporu",
            "report",
            "write_report",
            False,
            True,
            0.0,
            "Başarı, başarısızlık ve sonraki adım açıkça yazıldı.",
            "Eksik ölçüm varsa büyütme kararı verme.",
        ),
    ]
    return VenturePlan(
        id=str(venture_id),
        name=" ".join(str(name or "Girişim").split())[:120],
        objective=" ".join(str(objective or "").split())[:500],
        evaluation=evaluation,
        budget_limit=budget,
        time_limit_minutes=max(1, min(10_080, int(time_limit_minutes))),
        max_attempts=max(1, min(20, int(max_attempts))),
        steps=steps,
        kill_switch=(
            "Bütçe, süre, deneme, güvenlik veya kullanıcı talimatı sınırı aşılırsa "
            "tüm dış etkili adımları durdur; sonucu raporla."
        ),
        created_at=_now(),
    )


def action_requires_approval(action: str) -> bool:
    return _clean(action) in APPROVAL_ACTIONS


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
