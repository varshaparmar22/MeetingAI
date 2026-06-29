"""sprint4_subscriptions

Adds Stripe billing foundation:
- `subscriptions` table (one per workspace; plan/status/Stripe linkage).
- `meetings.file_size_bytes` (so storage usage can be metered against plan limits).
- Backfills a FREE/ACTIVE subscription for every existing workspace.

Revision ID: c3a2b1d4e5f6
Revises: b2f1c3d4e5a6
Create Date: 2026-06-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "c3a2b1d4e5f6"
down_revision: Union[str, None] = "b2f1c3d4e5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("meetings", sa.Column("file_size_bytes", sa.BigInteger(), nullable=True))

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan", sa.String(length=50), nullable=False, server_default="free"),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id"),
    )
    op.create_index("ix_subscriptions_workspace_id", "subscriptions", ["workspace_id"])
    op.create_index("ix_subscriptions_stripe_customer_id", "subscriptions", ["stripe_customer_id"])
    op.create_index("ix_subscriptions_stripe_subscription_id", "subscriptions", ["stripe_subscription_id"])

    # Backfill a Free/active subscription for every existing workspace.
    op.execute(
        """
        INSERT INTO subscriptions (id, workspace_id, plan, status, cancel_at_period_end, created_at, updated_at)
        SELECT gen_random_uuid(), w.id, 'free', 'active', false, now(), now()
        FROM workspaces w
        WHERE NOT EXISTS (SELECT 1 FROM subscriptions s WHERE s.workspace_id = w.id)
        """
    )


def downgrade() -> None:
    op.drop_index("ix_subscriptions_stripe_subscription_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_stripe_customer_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_workspace_id", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_column("meetings", "file_size_bytes")
