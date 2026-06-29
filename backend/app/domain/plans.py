"""
Subscription plan definitions — the single source of truth for tier limits
and prices. Used by the billing endpoints (advertise plans), the enforcement
layer (gate uploads/members/storage) and Stripe (create prices).

Prices are currency-aware: USD for international, INR for domestic-India
accounts (which can't accept USD). The active currency is `settings.STRIPE_CURRENCY`.
A limit of `None` means "unlimited" (Enterprise).
"""

from dataclasses import dataclass
from typing import Optional

from app.core.config import settings
from app.domain.enums import SubscriptionPlan


@dataclass(frozen=True)
class PlanLimits:
    name: str
    meetings_per_month: Optional[int]   # None = unlimited
    max_members: Optional[int]          # None = unlimited
    storage_mb: Optional[int]           # None = unlimited


PLAN_LIMITS: dict[SubscriptionPlan, PlanLimits] = {
    SubscriptionPlan.FREE: PlanLimits("Free", meetings_per_month=5, max_members=1, storage_mb=500),
    SubscriptionPlan.PRO: PlanLimits("Pro", meetings_per_month=100, max_members=5, storage_mb=10_240),
    SubscriptionPlan.BUSINESS: PlanLimits("Business", meetings_per_month=500, max_members=25, storage_mb=51_200),
    SubscriptionPlan.ENTERPRISE: PlanLimits("Enterprise", meetings_per_month=None, max_members=None, storage_mb=None),
}

# Monthly price per plan, per currency (major units; None = custom/Enterprise).
PRICES: dict[str, dict[SubscriptionPlan, Optional[float]]] = {
    "usd": {SubscriptionPlan.FREE: 0, SubscriptionPlan.PRO: 9, SubscriptionPlan.BUSINESS: 29, SubscriptionPlan.ENTERPRISE: None},
    "inr": {SubscriptionPlan.FREE: 0, SubscriptionPlan.PRO: 799, SubscriptionPlan.BUSINESS: 2499, SubscriptionPlan.ENTERPRISE: None},
}

CURRENCY_SYMBOL = {"usd": "$", "inr": "₹"}


def active_currency() -> str:
    cur = (settings.STRIPE_CURRENCY or "usd").lower()
    return cur if cur in PRICES else "usd"


def get_limits(plan: SubscriptionPlan) -> PlanLimits:
    return PLAN_LIMITS.get(plan, PLAN_LIMITS[SubscriptionPlan.FREE])


def get_price(plan: SubscriptionPlan, currency: Optional[str] = None) -> Optional[float]:
    """Monthly price for a plan in the active (or given) currency. None = custom."""
    cur = (currency or active_currency()).lower()
    return PRICES.get(cur, PRICES["usd"]).get(plan)


def price_minor_units(plan: SubscriptionPlan, currency: Optional[str] = None) -> int:
    """Stripe amount in the smallest currency unit (paise/cents)."""
    price = get_price(plan, currency) or 0
    return int(round(price * 100))
