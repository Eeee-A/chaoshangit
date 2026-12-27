"""add user_click_logs

Revision ID: 20260715_1653
Revises: a97e6d03769f
Create Date: 2026-07-15 16:53:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '20260715_1653'
down_revision: Union[str, Sequence[str], None] = 'a97e6d03769f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_click_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('item_type', sa.String(length=20), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('click_count', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'item_type', 'item_id', name='uq_user_click'),
        mysql_charset='utf8mb4',
        mysql_engine='InnoDB',
    )
    op.create_index(op.f('ix_user_click_logs_user_id'), 'user_click_logs', ['user_id'])


def downgrade() -> None:
    op.drop_index(op.f('ix_user_click_logs_user_id'), table_name='user_click_logs')
    op.drop_table('user_click_logs')
