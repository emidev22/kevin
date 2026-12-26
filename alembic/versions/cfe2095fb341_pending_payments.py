"""Keep confirmed sale proceeds and refunds that exceed balance limits."""

import sqlalchemy as sa

from alembic import op

revision = "cfe2095fb341"
down_revision = "ef83c0a34128"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pending_payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("character_id", sa.Uuid(), sa.ForeignKey("characters.id"), nullable=False),
        sa.Column("resource", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("transaction_type", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("user_notes", sa.String()),
        sa.Column("authorizer_discord_id", sa.BigInteger(), nullable=False),
        sa.Column("interaction_id", sa.BigInteger()),
    )
    op.create_index("ix_pending_payments_character_id", "pending_payments", ["character_id"])


def downgrade() -> None:
    op.drop_table("pending_payments")
