"""Add S3 and processing fields to meetings table.

Revision ID: 002
Revises: 001
Create Date: 2026-06-22 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add S3 storage columns
    op.add_column('meetings', sa.Column('s3_key', sa.String(500), nullable=True))
    op.add_column('meetings', sa.Column('s3_url', sa.String(500), nullable=True))

    # Add processing columns
    op.add_column('meetings', sa.Column('job_id', sa.String(255), nullable=True))

    # Add transcript and summary columns
    op.add_column('meetings', sa.Column('transcript', sa.Text(), nullable=True))
    op.add_column('meetings', sa.Column('summary', sa.Text(), nullable=True))

    # Add JSON columns for action items and key topics
    op.add_column('meetings', sa.Column('action_items', postgresql.JSON(), nullable=True))
    op.add_column('meetings', sa.Column('key_topics', postgresql.JSON(), nullable=True))


def downgrade() -> None:
    # Remove columns in reverse order
    op.drop_column('meetings', 'key_topics')
    op.drop_column('meetings', 'action_items')
    op.drop_column('meetings', 'summary')
    op.drop_column('meetings', 'transcript')
    op.drop_column('meetings', 'job_id')
    op.drop_column('meetings', 's3_url')
    op.drop_column('meetings', 's3_key')
