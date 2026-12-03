"""Безопасный повтор создания персоны и данные для расчёта именной попытки."""

import sqlalchemy as sa
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('attempts', sa.Column('personal_gender', sa.String(10), nullable=True))
    op.create_table(
        'participant_registrations',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('person_id', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ['person_id'],
            ['persons.id'],
            name=op.f('fk_participant_registrations_person_id_persons'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_participant_registrations')),
    )
    op.create_index(op.f('ix_participant_registrations_person_id'), 'participant_registrations', ['person_id'])


def downgrade() -> None:
    op.drop_table('participant_registrations')
    op.drop_column('attempts', 'personal_gender')
