"""Store retraining requests and downtime progress."""

import sqlalchemy as sa

from alembic import op

revision = "a3b61072ce49"
down_revision = "5c20ad17b602"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the retraining project table."""
    op.create_table(
        "retraining_projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("character_id", sa.Uuid(), sa.ForeignKey("characters.id"), nullable=False),
        sa.Column("change", sa.String(), nullable=False),
        sa.Column("days_required", sa.Integer(), nullable=False),
        sa.Column("days_spent", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.CheckConstraint("days_required > 0", name="ck_retraining_positive_cost"),
        sa.CheckConstraint("days_spent BETWEEN 0 AND days_required", name="ck_retraining_progress"),
    )
    op.create_index("ix_retraining_projects_character_id", "retraining_projects", ["character_id"])
    op.create_index(
        "uq_open_retraining_character",
        "retraining_projects",
        ["character_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )


def downgrade() -> None:
    """Remove retraining projects."""
    op.drop_table("retraining_projects")
