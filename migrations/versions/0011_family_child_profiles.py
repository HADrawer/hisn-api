"""Add parent-owned fictional profiles without changing existing child accounts."""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = depends_on = None

def upgrade():
    op.create_table('family_child_profiles',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('age', sa.Integer(), nullable=False),
        sa.Column('importance', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.CheckConstraint('age BETWEEN 1 AND 17', name='ck_family_profile_age'),
        sa.CheckConstraint('importance BETWEEN 0 AND 100', name='ck_family_profile_importance'))
    op.create_index('ix_family_child_profiles_parent_id', 'family_child_profiles', ['parent_id'])

def downgrade():
    op.drop_table('family_child_profiles')
