"""Persist registration and Foundry provisioning."""

import sqlalchemy as sa
from alembic import op

revision = "f2dc089b17d0"
down_revision = "c94db6ef231a"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "registrations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discord_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("reviewer_id", sa.BigInteger()),
        sa.Column("reason", sa.String()),
        sa.Column("foundry_user_id", sa.String()),
        sa.Column("foundry_folder_id", sa.String()),
        sa.Column("foundry_actor_id", sa.String()),
        sa.Column("provisioned", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_registrations_discord_id", "registrations", ["discord_id"])


def downgrade():
    op.drop_table("registrations")
