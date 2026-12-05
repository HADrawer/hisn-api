"""Record privacy actions without storing activity payloads."""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'privacy_audit_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('relationship_id', sa.String(36), sa.ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event', sa.String(32), nullable=False),
        sa.Column('occurred_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_privacy_audit_events_relationship_id', 'privacy_audit_events', ['relationship_id'])


def downgrade():
    op.drop_index('ix_privacy_audit_events_relationship_id', table_name='privacy_audit_events')
    op.drop_table('privacy_audit_events')
