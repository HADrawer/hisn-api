"""Persist privacy-preserving API rate-limit buckets."""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('api_rate_limits',
        sa.Column('bucket_key', sa.String(64), primary_key=True),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False))
    op.create_index('ix_api_rate_limits_expires_at', 'api_rate_limits', ['expires_at'])


def downgrade():
    op.drop_index('ix_api_rate_limits_expires_at', table_name='api_rate_limits')
    op.drop_table('api_rate_limits')
