"""仅允许空表降级。"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "runs",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.project_id"), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("idem", sa.String(200), nullable=False),
        sa.Column("record", sa.Text, nullable=False),
        sa.UniqueConstraint("project_id", "idem"),
        sa.PrimaryKeyConstraint("project_id", "run_id"),
    )


def downgrade():
    if op.get_bind().exec_driver_sql("SELECT 1 FROM runs LIMIT 1").first():
        raise RuntimeError("表非空，请从完整备份恢复")
    op.drop_table("runs")
