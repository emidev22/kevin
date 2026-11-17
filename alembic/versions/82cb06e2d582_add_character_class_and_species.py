"""add character class and species

Revision ID: 82cb06e2d582
Revises: 4a68ecba974e
Create Date: 2026-11-16 17:00:26.037658

"""

from __future__ import annotations

from typing import TYPE_CHECKING

import sqlalchemy as sa

from alembic import op

if TYPE_CHECKING:
    from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "82cb06e2d582"
down_revision: str | Sequence[str] | None = "4a68ecba974e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "characters",
        sa.Column("class_name", sa.String(), nullable=False, server_default="Unknown"),
    )
    op.add_column(
        "characters",
        sa.Column("species", sa.String(), nullable=False, server_default="Unspecified"),
    )
    op.alter_column("characters", "class_name", server_default=None)
    op.alter_column("characters", "species", server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("characters", "species")
    op.drop_column("characters", "class_name")
