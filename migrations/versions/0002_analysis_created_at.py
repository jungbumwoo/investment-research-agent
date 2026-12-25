"""Record the database creation time of each analysis in UTC."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name == "mysql":
        column_type = mysql.DATETIME(fsp=6)
        default = sa.text("(UTC_TIMESTAMP(6))")
    else:
        column_type = sa.DateTime()
        default = sa.text("(strftime('%Y-%m-%d %H:%M:%f', 'now'))")

    op.add_column(
        "analyses",
        sa.Column("created_at", column_type, nullable=False, server_default=default),
    )


def downgrade() -> None:
    op.drop_column("analyses", "created_at")
