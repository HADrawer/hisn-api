from alembic import op
import sqlalchemy as sa
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('email',sa.String(254),nullable=False),sa.Column('password',sa.String(255),nullable=False))
    op.create_index('ix_users_email','users',['email'],unique=True)
    op.create_table('children',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('owner_id',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('name',sa.String(80),nullable=False),sa.Column('age',sa.Integer(),nullable=False),*[sa.Column(k,sa.Boolean(),nullable=False) for k in ('screen_time','apps','websites','sessions')])
    op.create_index('ix_children_owner_id','children',['owner_id'])
    op.create_table('activities',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('child_id',sa.Integer(),sa.ForeignKey('children.id',ondelete='CASCADE'),nullable=False),sa.Column('category',sa.String(20),nullable=False),sa.Column('minutes',sa.Float(),nullable=False),sa.Column('occurred_at',sa.DateTime(timezone=True),nullable=False),sa.Column('source',sa.String(20),nullable=False))
    op.create_index('ix_activities_child_id','activities',['child_id'])

def downgrade():
    op.drop_table('activities')
    op.drop_table('children')
    op.drop_table('users')
