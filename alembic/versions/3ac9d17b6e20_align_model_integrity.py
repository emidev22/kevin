"""Align database schema with current model definitions.

Revision ID: 3ac9d17b6e20
Revises: 6bae862f0832
Create Date: 2026-11-11
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

if TYPE_CHECKING:
    from collections.abc import Sequence

revision: str = "3ac9d17b6e20"
down_revision: str | Sequence[str] | None = "6bae862f0832"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Align existing tables, enum storage, indexes, and model constraints."""
    op.rename_table("characterattributes", "character_attributes")
    op.drop_constraint("characterattributes_pkey", "character_attributes", type_="primary")
    op.add_column("character_attributes", sa.Column("id", sa.Uuid(), nullable=True))
    op.add_column(
        "character_attributes",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE character_attributes SET id = gen_random_uuid(), created_at = now()")
    op.alter_column("character_attributes", "id", nullable=False)
    op.alter_column("character_attributes", "created_at", nullable=False)
    op.create_primary_key("character_attributes_pkey", "character_attributes", ["id"])
    op.create_unique_constraint("uq_character_attributes_character_id", "character_attributes", ["character_id"])

    op.alter_column(
        "turns",
        "status",
        existing_type=sa.Enum("INTAKE", "ACTIVE", "WRAPUP", "COMPLETED", name="turnstatus"),
        type_=sa.String(length=9),
        postgresql_using="lower(status::text)",
    )
    op.execute("DROP TYPE turnstatus")

    op.alter_column(
        "character_skills",
        "skill_type",
        existing_type=sa.Enum("CORE", "LORE", name="skilltype"),
        type_=sa.String(),
        postgresql_using="lower(skill_type::text)",
    )
    op.execute("DROP TYPE skilltype")

    op.drop_index("idx_ledger_message", table_name="ledger_transactions")
    op.create_check_constraint("ck_cohorts_level_range", "cohorts", "level BETWEEN 1 AND 15")
    op.create_check_constraint(
        "ck_cohort_milestones_level_range", "cohort_milestones", "reached_level BETWEEN 1 AND 15"
    )
    op.create_check_constraint("ck_character_skills_rank_range", "character_skills", "rank BETWEEN 0 AND 4")
    op.create_unique_constraint("uq_character_skills_character_slug", "character_skills", ["character_id", "slug"])


def downgrade() -> None:
    """Restore the previous schema representation."""
    op.drop_constraint("uq_character_skills_character_slug", "character_skills", type_="unique")
    op.drop_constraint("ck_character_skills_rank_range", "character_skills", type_="check")
    op.drop_constraint("ck_cohort_milestones_level_range", "cohort_milestones", type_="check")
    op.drop_constraint("ck_cohorts_level_range", "cohorts", type_="check")

    op.execute("CREATE TYPE skilltype AS ENUM ('CORE', 'LORE')")
    op.alter_column(
        "character_skills",
        "skill_type",
        existing_type=sa.String(),
        type_=postgresql.ENUM("CORE", "LORE", name="skilltype", create_type=False),
        postgresql_using="upper(skill_type::text)::skilltype",
    )

    op.execute("CREATE TYPE turnstatus AS ENUM ('INTAKE', 'ACTIVE', 'WRAPUP', 'COMPLETED')")
    op.alter_column(
        "turns",
        "status",
        existing_type=sa.String(length=9),
        type_=postgresql.ENUM("INTAKE", "ACTIVE", "WRAPUP", "COMPLETED", name="turnstatus", create_type=False),
        postgresql_using="upper(status::text)::turnstatus",
    )

    op.create_index("idx_ledger_message", "ledger_transactions", ["ledger_message_id"], unique=False)
    op.drop_constraint("uq_character_attributes_character_id", "character_attributes", type_="unique")
    op.drop_constraint("character_attributes_pkey", "character_attributes", type_="primary")
    op.drop_column("character_attributes", "created_at")
    op.drop_column("character_attributes", "id")
    op.create_primary_key("characterattributes_pkey", "character_attributes", ["character_id"])
    op.rename_table("character_attributes", "characterattributes")
