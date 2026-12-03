"""Сохранять настройку показа выбранного порядка."""

import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('questions', sa.Column('show_ranking_order', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.execute(
        """
        UPDATE questions
        SET show_ranking_order = false
        WHERE question_type = 'ranking'
          AND test_id IN (SELECT id FROM tests WHERE code IN ('domiki_emotion_primary', 'domiki_emotion_middle'))
        """
    )


def downgrade() -> None:
    op.drop_column('questions', 'show_ranking_order')
