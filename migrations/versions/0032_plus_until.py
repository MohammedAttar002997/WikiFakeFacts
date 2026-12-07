"""plus_until: the date a player's Plus plan runs until (plans.py)

Revision ID: 0032_plus_until
Revises: 0031_follows
Create Date: 2026-12-07 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0032_plus_until'
down_revision = '0031_follows'
branch_labels = None
depends_on = None


def upgrade():
    # A new nullable column only: the code that's live while this is applied doesn't notice, and every player starts
    # on the free plan
    with op.batch_alter_table('user') as batch_op:
        batch_op.add_column(sa.Column('plus_until', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('user') as batch_op:
        batch_op.drop_column('plus_until')
