"""Add a separate cache for physical Foundry compendium items."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "5e4c2a089b71"
down_revision = "85d0108eba7c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "foundry_compendium_items",
        sa.Column("uuid", sa.Text(), primary_key=True),
        sa.Column("pack_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("item_type", sa.Text(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=True),
        sa.Column("price", JSONB(none_as_null=True), nullable=True),
        sa.Column("img", sa.Text(), nullable=True),
        sa.Column("listed", sa.Boolean(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_foundry_compendium_items_pack_id", "foundry_compendium_items", ["pack_id"])


def downgrade() -> None:
    op.drop_table("foundry_compendium_items")
