"""Add mission announcements and cycle-scoped player slots."""

import sqlalchemy as sa

from alembic import op

revision = "ef83c0a34128"
down_revision = "ae2431c7d412"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "missions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), sa.ForeignKey("cycles.id"), nullable=False),
        sa.Column("cohort_id", sa.Uuid(), sa.ForeignKey("cohorts.id"), nullable=False),
        sa.Column("gm_discord_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("hook", sa.String(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("cancelled", sa.Boolean(), nullable=False),
        sa.Column("announcement_id", sa.BigInteger(), unique=True),
        sa.Column("thread_id", sa.BigInteger()),
        sa.CheckConstraint("capacity BETWEEN 1 AND 25", name="ck_mission_capacity"),
        sa.UniqueConstraint("id", "cycle_id", name="uq_mission_cycle"),
    )
    op.create_index("ix_missions_cycle_id", "missions", ["cycle_id"])
    op.create_table(
        "mission_slots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("player_id", sa.Uuid(), sa.ForeignKey("players.id"), nullable=False),
        sa.ForeignKeyConstraint(["mission_id", "cycle_id"], ["missions.id", "missions.cycle_id"]),
        sa.UniqueConstraint("cycle_id", "player_id", name="uq_mission_slot_cycle_player"),
    )
    op.create_index("ix_mission_slots_mission_id", "mission_slots", ["mission_id"])


def downgrade() -> None:
    op.drop_table("mission_slots")
    op.drop_table("missions")
