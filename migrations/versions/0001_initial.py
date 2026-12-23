"""Create analyses and seed the watchlist."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analyses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("market", sa.String(2), nullable=False),
        sa.Column("symbol", sa.String(32)),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("verification_status", sa.String(12), nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column("error", sa.String(255)),
    )
    watchlist = op.create_table(
        "watchlist",
        sa.Column("market", sa.String(2), primary_key=True),
        sa.Column("symbol", sa.String(32), primary_key=True),
    )
    op.bulk_insert(watchlist, [{"market": "US", "symbol": "AAPL"}, {"market": "KR", "symbol": "005930"}])


def downgrade() -> None:
    op.drop_table("watchlist")
    op.drop_table("analyses")
