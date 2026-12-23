"""R16b 项目索引。回滚仅允许空库。"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "projects",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(128), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.String(28), nullable=False),
        sa.Column("updated_at", sa.String(28), nullable=False),
        sa.CheckConstraint("length(name) BETWEEN 1 AND 200", name="project_name"),
        sa.CheckConstraint("status IN ('active','archived')", name="project_status"),
    )
    op.create_index("projects_by_owner", "projects", ["owner", "status"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM projects LIMIT 1")).first():
        raise RuntimeError("项目库非空，禁止降级。请从已验证备份恢复到新目录")
    op.drop_table("projects")
