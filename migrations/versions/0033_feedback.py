"""feedback: messages sent from the feedback page

Revision ID: 0033_feedback
Revises: 0032_plus_until
Create Date: 2026-12-23 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0033_feedback'
down_revision = '0032_plus_until'
branch_labels = None
depends_on = None


def upgrade():
    # A new table only, so the code that's live while this is applied doesn't notice
    op.create_table(
        'feedback',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('language', sa.String(length=5), nullable=False),
        sa.Column('form_id', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('handled_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('form_id', name='uq_feedback_form'),
    )
    op.create_index('ix_feedback_user_id', 'feedback', ['user_id'])


def downgrade():
    op.drop_index('ix_feedback_user_id', table_name='feedback')
    op.drop_table('feedback')
