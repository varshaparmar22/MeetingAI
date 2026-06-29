"""
Stripe billing end-to-end test against the LIVE Stripe TEST account.

Exercises: key validity -> Product/Price creation -> Checkout URL ->
real test subscription (pm_card_visa) -> our webhook-sync logic flips the
workspace to Pro. Cleans up the Stripe subscription + resets the row to Free.

Run: ./venv/Scripts/python.exe e2e_stripe_test.py
"""

import stripe

from app.core.config import settings
from app.infrastructure.database import SessionLocal
from app.infrastructure.models import Workspace
from app.services.subscription_service import subscription_service
from app.services.stripe_service import stripe_service
from app.domain.enums import SubscriptionPlan, SubscriptionStatus


def main() -> int:
    print("Stripe configured:", stripe_service.is_configured)
    if not stripe_service.is_configured:
        print("FAIL: STRIPE_SECRET_KEY not set"); return 1

    # 1) Key validity + idempotent product/price creation
    prices = stripe_service.ensure_prices()
    print("Prices ensured:", {p.value: pid for p, pid in prices.items()})

    db = SessionLocal()
    ws = db.query(Workspace).filter(Workspace.deleted_at.is_(None)).first()
    sub = subscription_service.get_or_create(db, ws.id)
    print(f"Test workspace: {ws.name} ({str(ws.id)[:8]}) | before: plan={sub.plan.value} status={sub.status.value}")

    # 2) Checkout session (this also creates/stores the Stripe customer)
    url = stripe_service.create_checkout_session(db, ws, sub, SubscriptionPlan.PRO, "billing-test@example.com")
    db.refresh(sub)
    print("Checkout URL:", url[:55], "...")
    print("Stripe customer:", sub.stripe_customer_id)

    # 3) Simulate a completed payment: attach a test card + create a real subscription
    stripe.api_key = settings.STRIPE_SECRET_KEY
    pm = stripe.PaymentMethod.attach("pm_card_visa", customer=sub.stripe_customer_id)
    stripe.Customer.modify(sub.stripe_customer_id, invoice_settings={"default_payment_method": pm.id})
    stripe_sub = stripe.Subscription.create(
        customer=sub.stripe_customer_id,
        items=[{"price": prices[SubscriptionPlan.PRO]}],
        metadata={"workspace_id": str(ws.id), "plan": "pro"},
    )
    print("Stripe subscription:", stripe_sub.id, "| status:", stripe_sub.status)

    # 4) Run the same sync our webhook runs
    stripe_service._apply_subscription(db, stripe_sub)
    db.refresh(sub)
    print(f"After sync: plan={sub.plan.value} status={sub.status.value} period_end={sub.current_period_end}")
    # Pass = checkout URL issued + our sync moved the workspace onto the Pro plan.
    # (Status may be 'incomplete' under India's recurring e-mandate rules, which the
    #  hosted Checkout page resolves — not something we can complete via raw API.)
    ok = bool(url) and sub.plan == SubscriptionPlan.PRO

    # 5) Cleanup — cancel the Stripe sub and reset the row to Free
    try:
        stripe.Subscription.cancel(stripe_sub.id)
    except Exception as e:
        print("(cleanup) cancel warning:", e)
    sub.plan = SubscriptionPlan.FREE
    sub.status = SubscriptionStatus.ACTIVE
    sub.stripe_subscription_id = None
    sub.cancel_at_period_end = False
    db.commit()
    db.close()
    print("Cleanup done (Stripe sub canceled, row reset to Free).")

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
