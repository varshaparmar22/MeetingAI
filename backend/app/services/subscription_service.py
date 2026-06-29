"""
Subscription & usage service.

Owns: reading/creating a workspace's subscription, computing current usage
(meetings this month, members, storage), and enforcing plan limits on upload.
Stripe-specific logic (checkout, webhooks) lives in stripe_service (Phase 2);
this layer is provider-agnostic and fully testable without Stripe.
"""

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.enums import SubscriptionPlan, SubscriptionStatus
from app.domain.plans import get_limits, get_price, active_currency
from app.infrastructure.models import Subscription, Meeting, WorkspaceMember


def _month_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class SubscriptionService:
    def get_or_create(self, db: Session, workspace_id: uuid.UUID) -> Subscription:
        """Return the workspace's subscription, lazily creating a Free one."""
        sub = db.scalar(select(Subscription).where(Subscription.workspace_id == workspace_id))
        if sub is None:
            sub = Subscription(
                workspace_id=workspace_id,
                plan=SubscriptionPlan.FREE,
                status=SubscriptionStatus.ACTIVE,
            )
            db.add(sub)
            db.commit()
            db.refresh(sub)
        return sub

    def get_usage(self, db: Session, workspace_id: uuid.UUID) -> dict:
        """Current-period usage for a workspace."""
        meetings_this_month = db.scalar(
            select(func.count(Meeting.id)).where(
                Meeting.workspace_id == workspace_id,
                Meeting.deleted_at.is_(None),
                Meeting.created_at >= _month_start_utc(),
            )
        ) or 0

        storage_bytes = db.scalar(
            select(func.coalesce(func.sum(Meeting.file_size_bytes), 0)).where(
                Meeting.workspace_id == workspace_id,
                Meeting.deleted_at.is_(None),
            )
        ) or 0

        members = db.scalar(
            select(func.count()).select_from(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id
            )
        ) or 0

        return {
            "meetings_this_month": int(meetings_this_month),
            "storage_mb": round(int(storage_bytes) / (1024 * 1024), 2),
            "members": int(members),
        }

    def get_overview(self, db: Session, workspace_id: uuid.UUID) -> dict:
        """Combined plan + limits + usage, for the billing UI."""
        sub = self.get_or_create(db, workspace_id)
        limits = get_limits(sub.plan)
        usage = self.get_usage(db, workspace_id)
        return {
            "plan": sub.plan.value,
            "status": sub.status.value,
            "cancel_at_period_end": sub.cancel_at_period_end,
            "current_period_end": sub.current_period_end,
            "limits": {
                "meetings_per_month": limits.meetings_per_month,
                "max_members": limits.max_members,
                "storage_mb": limits.storage_mb,
                "price": get_price(sub.plan),
                "currency": active_currency(),
            },
            "usage": usage,
        }

    def assert_can_upload(self, db: Session, workspace_id: uuid.UUID, incoming_bytes: int = 0) -> None:
        """Raise 402 if a new upload would exceed the plan's monthly or storage limit."""
        sub = self.get_or_create(db, workspace_id)
        limits = get_limits(sub.plan)
        usage = self.get_usage(db, workspace_id)

        if (
            limits.meetings_per_month is not None
            and usage["meetings_this_month"] >= limits.meetings_per_month
        ):
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Monthly meeting limit reached for the {limits.name} plan "
                    f"({usage['meetings_this_month']}/{limits.meetings_per_month}). "
                    f"Upgrade your plan to upload more."
                ),
            )

        if limits.storage_mb is not None:
            projected_mb = usage["storage_mb"] + incoming_bytes / (1024 * 1024)
            if projected_mb > limits.storage_mb:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=(
                        f"Storage limit reached for the {limits.name} plan "
                        f"({usage['storage_mb']:.0f}/{limits.storage_mb} MB). "
                        f"Upgrade your plan or delete old meetings."
                    ),
                )


subscription_service = SubscriptionService()
