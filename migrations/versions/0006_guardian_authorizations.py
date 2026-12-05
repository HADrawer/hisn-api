"""Add guardian-verification requests without enabling real monitoring."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'guardian_authorizations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('relationship_id', sa.String(36), sa.ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('requested_at', sa.BigInteger(), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('relationship_id', name='uq_guardian_relationship'),
    )
    op.create_index('ix_guardian_authorizations_relationship_id', 'guardian_authorizations', ['relationship_id'])
    op.create_table(
        'monitoring_consents',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('relationship_id', sa.String(36), sa.ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), nullable=False),
        sa.Column('policy_version', sa.String(32), nullable=False),
        sa.Column('event', sa.String(16), nullable=False),
        sa.Column('actor_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('occurred_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_monitoring_consents_relationship_id', 'monitoring_consents', ['relationship_id'])


def downgrade():
    op.drop_index('ix_monitoring_consents_relationship_id', table_name='monitoring_consents')
    op.drop_table('monitoring_consents')
    op.drop_index('ix_guardian_authorizations_relationship_id', table_name='guardian_authorizations')
    op.drop_table('guardian_authorizations')
