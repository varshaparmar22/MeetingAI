"""
Stripe billing service (Phase 2).

Owns all Stripe interaction: idempotent Product/Price creation, Checkout
Sessions (upgrade), Customer Portal (manage/cancel), and webhook handling that
syncs Stripe state back into our `subscriptions` table.

Plan <-> Stripe mapping is by Price `lookup_key`, so re-running never creates
duplicate products. The plan is also stamped into subscription metadata so
webhooks can resolve it without extra lookups.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.domain.enums import SubscriptionPlan, SubscriptionStatus
from app.domain.plans import get_limits, price_minor_units, active_currency
from app.infrastructure.models import Subscription, Workspace

logger = logging.getLogger(__name__)


def _f(obj, key, default=None):
    """Safe field access for Stripe objects (StripeObject) and plain dicts.

    Stripe's objects map attribute access to keys, so `obj.get(...)` is unreliable;
    subscript access works on both StripeObject and dict.
    """
    try:
        val = obj[key]
    except (KeyError, TypeError):
        return default
    return default if val is None else val


# Plans that are actually billable through Stripe (Free is free; Enterprise is sales-led).
BILLABLE_PLANS = (SubscriptionPlan.PRO, SubscriptionPlan.BUSINESS)

_LOOKUP_KEY = {
    SubscriptionPlan.PRO: "meetingmind_pro_monthly",
    SubscriptionPlan.BUSINESS: "meetingmind_business_monthly",
}

# Stripe subscription.status -> our enum
_STATUS_MAP = {
    "active": SubscriptionStatus.ACTIVE,
    "trialing": SubscriptionStatus.TRIALING,
    "past_due": SubscriptionStatus.PAST_DUE,
    "unpaid": SubscriptionStatus.PAST_DUE,
    "canceled": SubscriptionStatus.CANCELED,
    "incomplete": SubscriptionStatus.INCOMPLETE,
    "incomplete_expired": SubscriptionStatus.CANCELED,
}

_price_cache: dict[SubscriptionPlan, str] = {}


class StripeNotConfiguredError(RuntimeError):
    pass


class StripeService:
    def _init(self) -> None:
        """Set the API key, or raise a clear error if billing isn't configured."""
        key = settings.STRIPE_SECRET_KEY
        if not key or key.startswith("sk_test_your_key"):
            raise StripeNotConfiguredError(
                "Stripe is not configured. Set STRIPE_SECRET_KEY in backend/.env."
            )
        stripe.api_key = key

    @property
    def is_configured(self) -> bool:
        key = settings.STRIPE_SECRET_KEY
        return bool(key) and not key.startswith("sk_test_your_key")

    # ---- Products / Prices -------------------------------------------------

    def ensure_prices(self) -> dict[SubscriptionPlan, str]:
        """Create (once) and return the Stripe Price id for each billable plan.

        Idempotent via Price lookup_key — safe to call repeatedly.
        """
        global _price_cache
        if _price_cache:
            return _price_cache

        self._init()
        currency = active_currency()
        result: dict[SubscriptionPlan, str] = {}
        for plan in BILLABLE_PLANS:
            # Currency-specific lookup key so switching currency creates fresh prices
            # rather than reusing one in the wrong currency.
            lookup = f"{_LOOKUP_KEY[plan]}_{currency}"
            limits = get_limits(plan)
            existing = stripe.Price.list(lookup_keys=[lookup], active=True, limit=1)
            if existing.data:
                price = existing.data[0]
            else:
                product = stripe.Product.create(
                    name=f"MeetingMind {limits.name}",
                    metadata={"plan": plan.value},
                )
                price = stripe.Price.create(
                    product=product.id,
                    unit_amount=price_minor_units(plan, currency),
                    currency=currency,
                    recurring={"interval": "month"},
                    lookup_key=lookup,
                    metadata={"plan": plan.value},
                )
                logger.info(f"Created Stripe price for {plan.value} ({currency}): {price.id}")
            result[plan] = price.id

        _price_cache = result
        return result

    # ---- Customer ----------------------------------------------------------

    def _get_or_create_customer(
        self, db: Session, sub: Subscription, workspace: Workspace, email: Optional[str]
    ) -> str:
        if sub.stripe_customer_id:
            return sub.stripe_customer_id
        customer = stripe.Customer.create(
            email=email,
            name=workspace.name,
            metadata={"workspace_id": str(workspace.id)},
        )
        sub.stripe_customer_id = customer.id
        db.commit()
        return customer.id

    # ---- Checkout / Portal -------------------------------------------------

    def create_checkout_session(
        self, db: Session, workspace: Workspace, sub: Subscription,
        plan: SubscriptionPlan, email: Optional[str],
    ) -> str:
        """Return a Stripe Checkout URL for upgrading the workspace to `plan`."""
        if plan not in BILLABLE_PLANS:
            raise ValueError(f"{plan.value} is not a billable plan")
        self._init()
        price_id = self.ensure_prices()[plan]
        customer_id = self._get_or_create_customer(db, sub, workspace, email)

        session = stripe.checkout.Session.create(
            mode="subscription",
            customer=customer_id,
            client_reference_id=str(workspace.id),
            line_items=[{"price": price_id, "quantity": 1}],
            subscription_data={"metadata": {"workspace_id": str(workspace.id), "plan": plan.value}},
            allow_promotion_codes=True,
            success_url=f"{settings.FRONTEND_URL}/billing?checkout=success",
            cancel_url=f"{settings.FRONTEND_URL}/billing?checkout=cancel",
        )
        return session.url

    def create_portal_session(self, db: Session, sub: Subscription) -> str:
        """Return a Stripe Customer Portal URL (manage/cancel/update payment)."""
        self._init()
        if not sub.stripe_customer_id:
            raise ValueError("No Stripe customer for this workspace yet — upgrade first.")
        session = stripe.billing_portal.Session.create(
            customer=sub.stripe_customer_id,
            return_url=f"{settings.FRONTEND_URL}/billing",
        )
        return session.url

    # ---- Webhooks ----------------------------------------------------------

    def construct_event(self, payload: bytes, sig_header: str):
        if not settings.STRIPE_WEBHOOK_SECRET or settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_from"):
            raise StripeNotConfiguredError("STRIPE_WEBHOOK_SECRET not set")
        return stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)

    def handle_event(self, db: Session, event) -> None:
        etype = event["type"]
        obj = event["data"]["object"]
        logger.info(f"Stripe webhook: {etype}")

        if etype == "checkout.session.completed":
            sub_id = _f(obj, "subscription")
            if sub_id:
                self._init()
                stripe_sub = stripe.Subscription.retrieve(sub_id)
                self._apply_subscription(db, stripe_sub)

        elif etype in ("customer.subscription.created", "customer.subscription.updated"):
            self._apply_subscription(db, obj)

        elif etype == "customer.subscription.deleted":
            self._downgrade_to_free(db, obj)

        elif etype == "invoice.payment_failed":
            self._set_status_by_customer(db, _f(obj, "customer"), SubscriptionStatus.PAST_DUE)

        elif etype == "invoice.paid":
            self._set_status_by_customer(db, _f(obj, "customer"), SubscriptionStatus.ACTIVE)

    # ---- Webhook helpers ---------------------------------------------------

    def _find_subscription(
        self, db: Session, workspace_id: Optional[str] = None, customer_id: Optional[str] = None
    ) -> Optional[Subscription]:
        if workspace_id:
            try:
                row = db.scalar(select(Subscription).where(Subscription.workspace_id == uuid.UUID(workspace_id)))
                if row:
                    return row
            except (ValueError, TypeError):
                pass
        if customer_id:
            return db.scalar(select(Subscription).where(Subscription.stripe_customer_id == customer_id))
        return None

    @staticmethod
    def _period_end(stripe_sub) -> Optional[datetime]:
        cpe = _f(stripe_sub, "current_period_end")
        if not cpe:
            items = _f(_f(stripe_sub, "items", {}), "data", []) or []
            if items:
                cpe = _f(items[0], "current_period_end")
        return datetime.fromtimestamp(cpe, tz=timezone.utc) if cpe else None

    def _apply_subscription(self, db: Session, stripe_sub) -> None:
        meta = _f(stripe_sub, "metadata", {}) or {}
        row = self._find_subscription(
            db, workspace_id=_f(meta, "workspace_id"), customer_id=_f(stripe_sub, "customer")
        )
        if not row:
            logger.warning("Webhook subscription has no matching workspace; ignoring")
            return

        plan_value = _f(meta, "plan")
        try:
            row.plan = SubscriptionPlan(plan_value) if plan_value else row.plan
        except ValueError:
            pass
        row.status = _STATUS_MAP.get(_f(stripe_sub, "status"), SubscriptionStatus.ACTIVE)
        row.stripe_subscription_id = _f(stripe_sub, "id")
        row.stripe_customer_id = _f(stripe_sub, "customer") or row.stripe_customer_id
        row.current_period_end = self._period_end(stripe_sub)
        row.cancel_at_period_end = bool(_f(stripe_sub, "cancel_at_period_end"))
        db.commit()
        logger.info(f"Subscription synced: workspace={row.workspace_id} plan={row.plan.value} status={row.status.value}")

    def _downgrade_to_free(self, db: Session, stripe_sub) -> None:
        row = self._find_subscription(db, customer_id=_f(stripe_sub, "customer"))
        if not row:
            return
        row.plan = SubscriptionPlan.FREE
        row.status = SubscriptionStatus.CANCELED
        row.stripe_subscription_id = None
        row.cancel_at_period_end = False
        db.commit()
        logger.info(f"Subscription canceled -> Free: workspace={row.workspace_id}")

    def _set_status_by_customer(self, db: Session, customer_id: Optional[str], status: SubscriptionStatus) -> None:
        if not customer_id:
            return
        row = self._find_subscription(db, customer_id=customer_id)
        if row:
            row.status = status
            db.commit()


stripe_service = StripeService()
