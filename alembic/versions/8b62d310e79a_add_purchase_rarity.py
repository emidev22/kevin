"""Cache item rarity and record purchase downtime on deliveries."""

import sqlalchemy as sa

from alembic import op

revision = "8b62d310e79a"
down_revision = "f55e718c2410"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add rarity and backfill existing delivery costs to zero DT."""
    op.add_column("foundry_compendium_items", sa.Column("rarity", sa.String(), nullable=True))
    op.add_column(
        "inventory_deliveries", sa.Column("purchase_downtime", sa.Integer(), server_default="0", nullable=False)
    )
    op.alter_column("inventory_deliveries", "purchase_downtime", server_default=None)


def downgrade() -> None:
    """Remove the rarity and downtime fields."""
    op.drop_column("inventory_deliveries", "purchase_downtime")
    op.drop_column("foundry_compendium_items", "rarity")
