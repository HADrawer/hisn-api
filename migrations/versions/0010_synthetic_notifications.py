"""Synthetic-only notification preferences, encrypted device tokens and history."""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = depends_on = None


def upgrade():
    op.create_table('notification_devices',
        sa.Column('session_id', sa.String(36), sa.ForeignKey('cloud_sessions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('encrypted_token', sa.String(2048), nullable=False))
    op.create_index('ix_notification_devices_user_id', 'notification_devices', ['user_id'])
    op.create_table('notification_preferences',
        sa.Column('user_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('enabled', sa.Boolean(), nullable=False))
    op.create_table('synthetic_notifications',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('relationship_id', sa.String(36), sa.ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('is_read', sa.Boolean(), nullable=False))
    op.create_index('ix_synthetic_notifications_parent_id', 'synthetic_notifications', ['parent_id'])
    op.create_index('ix_synthetic_notifications_relationship_id', 'synthetic_notifications', ['relationship_id'])


def downgrade():
    op.drop_table('synthetic_notifications')
    op.drop_table('notification_preferences')
    op.drop_table('notification_devices')
