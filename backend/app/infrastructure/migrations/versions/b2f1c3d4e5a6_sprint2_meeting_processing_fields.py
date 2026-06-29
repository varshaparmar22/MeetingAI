"""sprint2_meeting_processing_fields

Adds the Sprint 2 processing columns to the meetings table (S3 location, job id,
transcript, summary, action_items, key_topics). These exist on the Meeting model
but were never migrated, which caused every meetings query to 500
(`column meetings.s3_key does not exist`).

Revision ID: b2f1c3d4e5a6
Revises: 902ea1b4c3a1
Create Date: 2026-06-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b2f1c3d4e5a6"
down_revision: Union[str, None] = "902ea1b4c3a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("meetings", sa.Column("s3_key", sa.String(length=500), nullable=True))
    op.add_column("meetings", sa.Column("s3_url", sa.String(length=500), nullable=True))
    op.add_column("meetings", sa.Column("job_id", sa.String(length=255), nullable=True))
    op.add_column("meetings", sa.Column("transcript", sa.Text(), nullable=True))
    op.add_column("meetings", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column("meetings", sa.Column("action_items", sa.JSON(), nullable=True))
    op.add_column("meetings", sa.Column("key_topics", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("meetings", "key_topics")
    op.drop_column("meetings", "action_items")
    op.drop_column("meetings", "summary")
    op.drop_column("meetings", "transcript")
    op.drop_column("meetings", "job_id")
    op.drop_column("meetings", "s3_url")
    op.drop_column("meetings", "s3_key")
