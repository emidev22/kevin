"""Save the confirmed sale payout until Foundry removes the item."""

import sqlalchemy as sa

from alembic import op

revision = "ae2431c7d412"
down_revision = "b3279b8f6e50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inventory_deliveries", sa.Column("sale_credits", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("inventory_deliveries", "sale_credits")
