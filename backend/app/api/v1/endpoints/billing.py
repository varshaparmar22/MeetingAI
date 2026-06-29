"""
Billing endpoints.

- Read-only: list plans, report the active workspace's subscription + usage.
- Stripe (Phase 2): create Checkout / Customer Portal sessions, and receive
  Stripe webhooks (no auth; verified by signature).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Header, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api import deps
from app.infrastructure.models import Workspace, User
from app.services.subscription_service import subscription_service
from app.services.stripe_service import stripe_service, StripeNotConfiguredError
from app.domain.enums import SubscriptionPlan
from app.domain.plans import PLAN_LIMITS, get_price, active_currency

logger = logging.getLogger(__name__)
router = APIRouter()


class CheckoutRequest(BaseModel):
    plan: str  # "pro" | "business"


@router.get("/plans")
def list_plans():
    """Public catalog of subscription tiers and their limits."""
    return {
        "currency": active_currency(),
        "plans": [
            {
                "id": plan.value,
                "name": limits.name,
                "price": get_price(plan),
                "currency": active_currency(),
                "meetings_per_month": limits.meetings_per_month,
                "max_members": limits.max_members,
                "storage_mb": limits.storage_mb,
            }
            for plan, limits in PLAN_LIMITS.items()
        ]
    }


@router.get("/subscription")
def get_subscription(
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Active workspace's plan, status, limits and current usage (for the billing UI)."""
    return subscription_service.get_overview(db, active_workspace.id)


@router.post("/checkout")
def create_checkout(
    body: CheckoutRequest,
    current_user: User = Depends(deps.get_current_user),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Create a Stripe Checkout session to upgrade the workspace to a paid plan."""
    try:
        plan = SubscriptionPlan(body.plan.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {body.plan}")

    if plan not in (SubscriptionPlan.PRO, SubscriptionPlan.BUSINESS):
        raise HTTPException(status_code=400, detail="Only Pro and Business are purchasable here.")

    sub = subscription_service.get_or_create(db, active_workspace.id)
    try:
        url = stripe_service.create_checkout_session(db, active_workspace, sub, plan, current_user.email)
    except StripeNotConfiguredError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    return {"url": url}


@router.post("/portal")
def create_portal(
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Create a Stripe Customer Portal session to manage/cancel the subscription."""
    sub = subscription_service.get_or_create(db, active_workspace.id)
    try:
        url = stripe_service.create_portal_session(db, sub)
    except StripeNotConfiguredError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"url": url}


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="Stripe-Signature"),
    db: Session = Depends(deps.get_db),
):
    """Receive Stripe events (no auth — verified by signature) and sync subscriptions."""
    payload = await request.body()
    try:
        event = stripe_service.construct_event(payload, stripe_signature)
    except StripeNotConfiguredError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    except Exception as e:  # signature failure / malformed payload
        logger.warning(f"Stripe webhook verification failed: {e}")
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    try:
        stripe_service.handle_event(db, event)
    except Exception as e:
        logger.error(f"Error handling Stripe event {event.get('type')}: {e}")
        # 200 anyway so Stripe doesn't hammer retries for a non-transient bug;
        # the error is logged for follow-up.
    return {"received": True}
