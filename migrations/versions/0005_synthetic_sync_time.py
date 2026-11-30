"""Record the last acknowledged synthetic device synchronization."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('synthetic_devices', sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('synthetic_devices', 'last_synced_at')
