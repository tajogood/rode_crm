
from alembic import op
import sqlalchemy as sa
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("users",sa.Column("department",sa.String(80),nullable=True))
    op.add_column("tasks",sa.Column("department",sa.String(80),nullable=True))
    op.add_column("tasks",sa.Column("category",sa.String(40),nullable=False,server_default="other"))
    op.add_column("tasks",sa.Column("description",sa.Text(),nullable=True))
    op.add_column("tasks",sa.Column("start_at",sa.DateTime(timezone=True),nullable=True))
    op.execute("UPDATE tasks SET category='customer' WHERE conversation_id IS NOT NULL")
    op.create_index("ix_tasks_category","tasks",["category"])

def downgrade():
    op.drop_index("ix_tasks_category",table_name="tasks")
    for col in ("start_at","description","category","department"):
        op.drop_column("tasks",col)
    op.drop_column("users","department")
