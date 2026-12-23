"""password sign in

Revision ID: 008e5de4333a
Revises: a66e08f26fb6
Create Date: 2026-12-23 08:50:47.514210

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '008e5de4333a'
down_revision = 'a66e08f26fb6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('admin_codes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('admin_id', sa.Integer(), nullable=False),
    sa.Column('purpose', sa.String(length=16), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('request_hash', sa.String(length=64), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['admin_id'], ['admin_users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_hash')
    )
    with op.batch_alter_table('admin_codes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_admin_codes_admin_id'), ['admin_id'], unique=False)

    op.create_table('admin_devices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('admin_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('label', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['admin_id'], ['admin_users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    with op.batch_alter_table('admin_devices', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_admin_devices_admin_id'), ['admin_id'], unique=False)

    with op.batch_alter_table('admin_users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email', sa.String(length=254), nullable=True))
        batch_op.add_column(sa.Column('failed_logins', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint('uq_admin_users_email', ['email'])
        # The authenticator columns are no longer used. They stay for now so that the version still running
        # during a deploy, or a roll back to it, can sign admins in. A later migration can drop them.
        batch_op.alter_column('totp_secret', existing_type=sa.String(length=64), nullable=True)


def downgrade():
    with op.batch_alter_table('admin_users', schema=None) as batch_op:
        # totp_secret stays nullable: admins made since then have no authenticator key.
        batch_op.drop_constraint('uq_admin_users_email', type_='unique')
        batch_op.drop_column('locked_until')
        batch_op.drop_column('failed_logins')
        batch_op.drop_column('email')

    with op.batch_alter_table('admin_devices', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_admin_devices_admin_id'))

    op.drop_table('admin_devices')
    with op.batch_alter_table('admin_codes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_admin_codes_admin_id'))

    op.drop_table('admin_codes')