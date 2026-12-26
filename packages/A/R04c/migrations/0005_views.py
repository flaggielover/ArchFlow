"""仅登记已通过适配核验的视图。"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "source_views",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.project_id"), nullable=False),
        sa.Column("view_id", sa.String(36), nullable=False),
        sa.Column("record", sa.Text, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("project_id", "view_id"),
    )


def downgrade():
    if op.get_bind().exec_driver_sql("SELECT 1 FROM source_views LIMIT 1").first():
        raise RuntimeError("已有来源记录，请从完整备份恢复")
    op.drop_table("source_views")
