"""Настройки доступа психологов к выдачам."""

import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('assignments', sa.Column('editors_only', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        'assignment_editors',
        sa.Column('assignment_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ['assignment_id'],
            ['assignments.id'],
            name=op.f('fk_assignment_editors_assignment_id_assignments'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['user_id'],
            ['psychologists.user_id'],
            name=op.f('fk_assignment_editors_user_id_psychologists'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('assignment_id', 'user_id', name=op.f('pk_assignment_editors')),
    )
    op.create_index(op.f('ix_assignment_editors_user_id'), 'assignment_editors', ['user_id'])


def downgrade() -> None:
    op.drop_table('assignment_editors')
    op.drop_column('assignments', 'editors_only')
