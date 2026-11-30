"""Add isolated synthetic invitation and relationship records."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('synthetic_invitations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('child_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE')),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False))
    op.create_index('ix_synthetic_invitations_parent_id', 'synthetic_invitations', ['parent_id'])
    op.create_table('synthetic_relationships',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('invitation_id', sa.String(36), sa.ForeignKey('synthetic_invitations.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('child_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False))
    op.create_index('ix_synthetic_relationships_parent_id', 'synthetic_relationships', ['parent_id'])
    op.create_index('ix_synthetic_relationships_child_id', 'synthetic_relationships', ['child_id'])


def downgrade():
    op.drop_index('ix_synthetic_relationships_child_id', table_name='synthetic_relationships')
    op.drop_index('ix_synthetic_relationships_parent_id', table_name='synthetic_relationships')
    op.drop_table('synthetic_relationships')
    op.drop_index('ix_synthetic_invitations_parent_id', table_name='synthetic_invitations')
    op.drop_table('synthetic_invitations')
