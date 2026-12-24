"""仅允许空表降级。"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "templates",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.project_id"), nullable=False),
        sa.Column("brief_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("record", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("project_id", "brief_id", "version"),
    )


def downgrade():
    if op.get_bind().exec_driver_sql("SELECT 1 FROM templates LIMIT 1").first():
        raise RuntimeError("表非空，请从完整备份恢复")
    op.drop_table("templates")
