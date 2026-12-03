"""Cache Foundry item descriptions and images."""

import sqlalchemy as sa

from alembic import op

revision = "27b0aa643918"
down_revision = "5e4c2a089b71"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("foundry_compendium_items", sa.Column("description", sa.Text(), nullable=True))
    op.create_table(
        "foundry_compendium_images",
        sa.Column("path", sa.Text(), primary_key=True),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("foundry_compendium_images")
    op.drop_column("foundry_compendium_items", "description")
