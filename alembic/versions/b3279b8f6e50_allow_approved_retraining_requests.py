"""Allow new retraining requests after a GM approves an earlier request."""

import sqlalchemy as sa

from alembic import op

revision = "b3279b8f6e50"
down_revision = "8b62d310e79a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Limit concurrent pending requests without blocking approved requests."""
    op.add_column("retraining_projects", sa.Column("request_channel_id", sa.BigInteger(), nullable=True))
    op.add_column("retraining_projects", sa.Column("request_message_id", sa.BigInteger(), nullable=True))
    op.drop_index("uq_open_retraining_character", table_name="retraining_projects")
    op.create_index(
        "uq_open_retraining_character",
        "retraining_projects",
        ["character_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    """Restore the earlier restriction when data permits it."""
    op.drop_index("uq_open_retraining_character", table_name="retraining_projects")
    op.create_index(
        "uq_open_retraining_character",
        "retraining_projects",
        ["character_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )
    op.drop_column("retraining_projects", "request_message_id")
    op.drop_column("retraining_projects", "request_channel_id")
