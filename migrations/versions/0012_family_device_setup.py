"""Development-only parent authorization and scoped fictional child devices."""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = depends_on = None

def upgrade():
    op.create_table('family_setup_authorizations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('used', sa.Boolean(), nullable=False))
    op.create_index('ix_family_setup_authorizations_parent_id', 'family_setup_authorizations', ['parent_id'])
    op.create_table('family_device_sessions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('profile_id', sa.String(36), sa.ForeignKey('family_child_profiles.id', ondelete='CASCADE'), nullable=False),
        sa.Column('credential_hash', sa.String(64), nullable=False),
        sa.Column('device_name', sa.String(80), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False))
    op.create_index('ix_family_device_sessions_profile_id', 'family_device_sessions', ['profile_id'])

def downgrade():
    op.drop_table('family_device_sessions')
    op.drop_table('family_setup_authorizations')
