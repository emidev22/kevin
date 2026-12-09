"""Add a prepared Foundry statistics snapshot to characters."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "5c20ad17b602"
down_revision = "3fd284e12a90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow characters to store a validated export."""
    op.add_column("characters", sa.Column("foundry_statistics", JSONB(none_as_null=True), nullable=True))


def downgrade() -> None:
    """Remove stored exports."""
    op.drop_column("characters", "foundry_statistics")
