"""Личный доступ к попытке и дата рождения, указанная при прохождении по QR."""

import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('attempts', sa.Column('personal_code_hash', sa.String(64), nullable=True))
    op.add_column('attempts', sa.Column('personal_session_hash', sa.String(64), nullable=True))
    op.add_column('attempts', sa.Column('personal_access_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('attempts', sa.Column('personal_birth_date', sa.Date(), nullable=True))


def downgrade() -> None:
    for column in ('personal_birth_date', 'personal_access_until', 'personal_session_hash', 'personal_code_hash'):
        op.drop_column('attempts', column)
