"""Create async_jobs table for PostgreSQL job queue.

Revision ID: 003
Revises: 002
Create Date: 2026-06-22 11:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum type
    status_enum = postgresql.ENUM(
        'pending', 'running', 'completed', 'failed', 'cancelled',
        name='jobstatus',
        create_type=False
    )
    status_enum.create(op.get_bind(), checkfirst=True)

    # Create async_jobs table
    op.create_table(
        'async_jobs',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('function_name', sa.String(255), nullable=False),
        sa.Column('args', postgresql.JSON(), nullable=True),
        sa.Column('kwargs', postgresql.JSON(), nullable=True),
        sa.Column('result', postgresql.JSON(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('status', sa.Enum('pending', 'running', 'completed', 'failed', 'cancelled', name='jobstatus', native_enum=False), nullable=False, server_default='pending'),
        sa.Column('progress', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('retries', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes
    op.create_index(op.f('ix_async_jobs_function_name'), 'async_jobs', ['function_name'], unique=False)
    op.create_index(op.f('ix_async_jobs_status'), 'async_jobs', ['status'], unique=False)
    op.create_index(op.f('ix_async_jobs_created_at'), 'async_jobs', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_async_jobs_created_at'), table_name='async_jobs')
    op.drop_index(op.f('ix_async_jobs_status'), table_name='async_jobs')
    op.drop_index(op.f('ix_async_jobs_function_name'), table_name='async_jobs')
    op.drop_table('async_jobs')

    # Drop enum type
    sa.Enum(name='jobstatus').drop(op.get_bind(), checkfirst=True)
