"""Order completed market reports by their actual finish time."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    timestamp = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
    op.add_column("analyses", sa.Column("completed_at", timestamp, nullable=True))


def downgrade() -> None:
    op.drop_column("analyses", "completed_at")
