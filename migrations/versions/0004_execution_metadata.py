"""Persist the final market model before evaluation."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("execution_metadata", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("analyses", "execution_metadata")
