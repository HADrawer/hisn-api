"""Track fixture receipt times and replay-prevention tombstones."""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    # Legacy rows have unknown receipt dates; do not invent a date or delete them.
    op.add_column('synthetic_batches', sa.Column('received_at', sa.BigInteger(), nullable=True))
    op.create_table('synthetic_deleted_batches',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('device_id', sa.String(36), sa.ForeignKey('synthetic_devices.id', ondelete='CASCADE'), nullable=False),
        sa.Column('batch_id', sa.String(64), nullable=False),
        sa.UniqueConstraint('device_id', 'batch_id', name='uq_synthetic_deleted_device_batch'))
    op.create_index('ix_synthetic_deleted_batches_device_id', 'synthetic_deleted_batches', ['device_id'])


def downgrade():
    op.drop_index('ix_synthetic_deleted_batches_device_id', table_name='synthetic_deleted_batches')
    op.drop_table('synthetic_deleted_batches')
    op.drop_column('synthetic_batches', 'received_at')
