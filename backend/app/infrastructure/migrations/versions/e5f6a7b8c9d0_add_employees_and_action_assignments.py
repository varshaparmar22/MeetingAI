"""add_employees_and_action_assignments

Adds the workspace employee directory and action-item assignment tables.
- employees: per-workspace directory (name/email/department) used to match
  meeting action-item owners to real people
- action_assignments: send records (pending/sent/failed) for assignment
  emails, with employee snapshots so the audit trail survives deletions

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-07-15
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'employees',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('department', sa.String(100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'email', name='uq_employees_workspace_email'),
    )
    op.create_index('ix_employees_workspace_id', 'employees', ['workspace_id'])

    op.create_table(
        'action_assignments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('meeting_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('action_index', sa.Integer(), nullable=False),
        sa.Column('employee_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('employee_name', sa.String(200), nullable=False),
        sa.Column('employee_email', sa.String(255), nullable=False),
        sa.Column('action_text', sa.Text(), nullable=False),
        # native_enum=False on the model → plain VARCHAR column
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['meeting_id'], ['meetings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('meeting_id', 'action_index', name='uq_assignments_meeting_action'),
    )
    op.create_index('ix_action_assignments_meeting_id', 'action_assignments', ['meeting_id'])


def downgrade() -> None:
    op.drop_index('ix_action_assignments_meeting_id', table_name='action_assignments')
    op.drop_table('action_assignments')

    op.drop_index('ix_employees_workspace_id', table_name='employees')
    op.drop_table('employees')
