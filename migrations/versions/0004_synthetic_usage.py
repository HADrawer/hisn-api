"""Add device-scoped synthetic usage testing tables."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('synthetic_devices',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('relationship_id', sa.String(36), sa.ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), nullable=False),
        sa.Column('credential_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.Column('daily_usage', sa.Boolean(), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False))
    op.create_index('ix_synthetic_devices_relationship_id', 'synthetic_devices', ['relationship_id'])
    op.create_table('synthetic_batches',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('device_id', sa.String(36), sa.ForeignKey('synthetic_devices.id', ondelete='CASCADE'), nullable=False),
        sa.Column('batch_id', sa.String(64), nullable=False),
        sa.Column('day', sa.String(10), nullable=False),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.UniqueConstraint('device_id', 'batch_id', name='uq_synthetic_device_batch'))
    op.create_index('ix_synthetic_batches_device_id', 'synthetic_batches', ['device_id'])


def downgrade():
    op.drop_index('ix_synthetic_batches_device_id', table_name='synthetic_batches')
    op.drop_table('synthetic_batches')
    op.drop_index('ix_synthetic_devices_relationship_id', table_name='synthetic_devices')
    op.drop_table('synthetic_devices')
