"""Persist crafting progress and its delivery link."""

import sqlalchemy as sa

from alembic import op

revision = "f55e718c2410"
down_revision = "a3b61072ce49"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the crafting project table."""
    op.create_table(
        "crafting_projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("character_id", sa.Uuid(), sa.ForeignKey("characters.id"), nullable=False),
        sa.Column("item_ref", sa.String(), nullable=False),
        sa.Column("item_name", sa.String(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("setup_days", sa.Integer(), nullable=False),
        sa.Column("check_result", sa.String(), nullable=False),
        sa.Column("extra_days", sa.Integer(), nullable=False),
        sa.Column("upbs_spent", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("delivery_id", sa.Uuid(), sa.ForeignKey("inventory_deliveries.id"), unique=True),
    )
    op.create_index("ix_crafting_projects_character_id", "crafting_projects", ["character_id"])


def downgrade() -> None:
    """Remove the crafting project table."""
    op.drop_table("crafting_projects")
