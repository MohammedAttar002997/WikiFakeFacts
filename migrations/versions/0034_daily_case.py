"""daily_case, case_play: the daily case (three suspects, one liar) and each player's go at it

Revision ID: 0034_daily_case
Revises: 0033_feedback
Create Date: 2026-12-27 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0034_daily_case'
down_revision = '0033_feedback'
branch_labels = None
depends_on = None


def upgrade():
    # New tables only, so the code that's live while this is applied doesn't notice
    op.create_table(
        'daily_case',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('date', sa.String(length=10), nullable=False),
        sa.Column('topic', sa.String(length=100), nullable=False),
        sa.Column('case_json', sa.Text(), nullable=False),
        sa.Column('texts_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('date', name='uq_daily_case_date'),
    )
    op.create_table(
        'case_play',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('case_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('asked', sa.Integer(), nullable=False),
        sa.Column('talk_json', sa.Text(), nullable=False),
        sa.Column('busy_until', sa.DateTime(), nullable=True),
        sa.Column('accused', sa.Integer(), nullable=True),
        sa.Column('correct', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['case_id'], ['daily_case.id']),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('case_id', 'user_id', name='uq_case_play'),
    )
    op.create_index('ix_case_play_user_id', 'case_play', ['user_id'])


def downgrade():
    op.drop_index('ix_case_play_user_id', table_name='case_play')
    op.drop_table('case_play')
    op.drop_table('daily_case')
