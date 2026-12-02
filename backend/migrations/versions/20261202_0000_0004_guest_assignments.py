"""Выдачи по ссылке и данные гостевых попыток."""

import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('assignments', sa.Column('guest_name_policy', sa.String(10), nullable=True))
    op.create_check_constraint(
        'guest_policy',
        'assignments',
        "guest_name_policy is null or (class_id is null and public_token is not null "
        "and guest_name_policy in ('hidden', 'optional', 'required'))",
    )
    op.alter_column('attempts', 'person_id', existing_type=sa.BigInteger(), nullable=True)
    op.add_column('attempts', sa.Column('guest_key_hash', sa.String(64), nullable=True))
    op.add_column('attempts', sa.Column('guest_name', sa.String(300), nullable=True))
    op.add_column('attempts', sa.Column('guest_birth_date', sa.Date(), nullable=True))
    op.add_column('attempts', sa.Column('guest_gender', sa.String(10), nullable=True))
    op.create_unique_constraint(op.f('uq_attempts_guest_key_hash'), 'attempts', ['guest_key_hash'])
    op.create_check_constraint('participant', 'attempts', '(person_id is null) <> (guest_key_hash is null)')


def downgrade() -> None:
    if op.get_bind().scalar(sa.text('select exists (select 1 from attempts where person_id is null)')):
        raise RuntimeError('Откат миграции невозможен, пока в базе есть гостевые попытки')
    op.drop_constraint(op.f('ck_attempts_participant'), 'attempts', type_='check')
    op.drop_constraint(op.f('uq_attempts_guest_key_hash'), 'attempts', type_='unique')
    for column in ('guest_key_hash', 'guest_name', 'guest_birth_date', 'guest_gender'):
        op.drop_column('attempts', column)
    op.alter_column('attempts', 'person_id', existing_type=sa.BigInteger(), nullable=False)
    op.drop_constraint(op.f('ck_assignments_guest_policy'), 'assignments', type_='check')
    op.drop_column('assignments', 'guest_name_policy')
