"""Add planned dates and campaign rules to cycles.

Revision ID: 3fd284e12a90
Revises: 9b71af204ced
"""

import sqlalchemy as sa

from alembic import op

revision = "3fd284e12a90"
down_revision = "9b71af204ced"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add optional fields so existing cycles remain intact."""
    op.add_column("cycles", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("cycles", sa.Column("end_date", sa.Date(), nullable=True))
    op.add_column("cycles", sa.Column("rules", sa.String(), nullable=True))
    op.add_column("cycles", sa.Column("announcement_id", sa.BigInteger(), nullable=True))
    op.create_table(
        "cycle_interests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), sa.ForeignKey("cycles.id"), nullable=False),
        sa.Column("player_id", sa.Uuid(), sa.ForeignKey("players.id"), nullable=False),
        sa.UniqueConstraint("cycle_id", "player_id", name="uq_cycle_interest_player"),
    )
    op.create_index("ix_cycle_interests_cycle_id", "cycle_interests", ["cycle_id"])
    op.create_index("ix_cycle_interests_player_id", "cycle_interests", ["player_id"])


def downgrade() -> None:
    """Remove the cycle planning fields."""
    op.drop_table("cycle_interests")
    op.drop_column("cycles", "announcement_id")
    op.drop_column("cycles", "rules")
    op.drop_column("cycles", "end_date")
    op.drop_column("cycles", "start_date")
