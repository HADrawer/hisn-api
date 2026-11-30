"""Add isolated synthetic cloud accounts and revocable sessions."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'cloud_users',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.String(10), nullable=False),
        sa.CheckConstraint("role IN ('parent', 'child')", name='ck_cloud_user_role'),
    )
    op.create_index('ix_cloud_users_email', 'cloud_users', ['email'], unique=True)
    op.create_table(
        'cloud_sessions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('refresh_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False),
    )
    op.create_index('ix_cloud_sessions_user_id', 'cloud_sessions', ['user_id'])


def downgrade():
    op.drop_index('ix_cloud_sessions_user_id', table_name='cloud_sessions')
    op.drop_table('cloud_sessions')
    op.drop_index('ix_cloud_users_email', table_name='cloud_users')
    op.drop_table('cloud_users')
