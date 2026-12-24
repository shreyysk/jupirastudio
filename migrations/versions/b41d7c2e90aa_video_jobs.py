"""video jobs

Revision ID: b41d7c2e90aa
Revises: 008e5de4333a
Create Date: 2026-12-24 12:50:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b41d7c2e90aa'
down_revision = '008e5de4333a'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('video_jobs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('media_id', sa.Integer(), nullable=False),
    sa.Column('place', sa.String(length=16), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('seconds', sa.Integer(), nullable=True),
    sa.Column('main_key', sa.String(length=300), nullable=True),
    sa.Column('loop_key', sa.String(length=300), nullable=True),
    sa.Column('cover_key', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.ForeignKeyConstraint(['media_id'], ['media_files.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('media_id')
    )


def downgrade():
    op.drop_table('video_jobs')
