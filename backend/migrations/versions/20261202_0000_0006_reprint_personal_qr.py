"""Сохранять возможность повторной печати для новых личных QR-кодов."""

import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('attempts', sa.Column('personal_code_seed', sa.String(43), nullable=True))


def downgrade() -> None:
    op.drop_column('attempts', 'personal_code_seed')
