"""add_cost_tracking_tables

Adds transcript_cache and api_costs tables (Blocker D fix).
- transcript_cache: avoids re-transcribing duplicate audio files (SHA256-keyed)
- api_costs: per-workspace cost logging for Whisper/LLM/S3 usage

Revision ID: d4e5f6a7b8c9
Revises: c3a2b1d4e5f6
Create Date: 2026-06-25
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'd4e5f6a7b8c9'
down_revision = 'c3a2b1d4e5f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'transcript_cache',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('file_hash', sa.String(64), nullable=False),
        sa.Column('transcript', sa.Text(), nullable=False),
        sa.Column('model_used', sa.String(100), nullable=False),
        sa.Column('cost_saved', sa.Float(), server_default='0.0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('file_hash', name='uq_transcript_cache_file_hash'),
    )
    op.create_index('ix_transcript_cache_file_hash', 'transcript_cache', ['file_hash'])

    op.create_table(
        'api_costs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('service', sa.String(50), nullable=False),
        sa.Column('operation', sa.String(100), nullable=False),
        sa.Column('cost', sa.Float(), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=True),
        sa.Column('metadata', sa.String(500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_api_costs_workspace_id', 'api_costs', ['workspace_id'])
    op.create_index('ix_api_costs_service', 'api_costs', ['service'])
    op.create_index('ix_api_costs_created_at', 'api_costs', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_api_costs_created_at', table_name='api_costs')
    op.drop_index('ix_api_costs_service', table_name='api_costs')
    op.drop_index('ix_api_costs_workspace_id', table_name='api_costs')
    op.drop_table('api_costs')

    op.drop_index('ix_transcript_cache_file_hash', table_name='transcript_cache')
    op.drop_table('transcript_cache')
