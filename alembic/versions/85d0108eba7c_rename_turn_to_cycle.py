"""Rename campaign turns to cycles."""

from alembic import op

revision = "85d0108eba7c"
down_revision = "bf61f62455dc"
branch_labels = None
depends_on = None


def _rename(old: str, new: str) -> None:
    op.rename_table(f"{old}s", f"{new}s")
    op.execute(f"ALTER TYPE {old}status RENAME TO {new}status")
    op.execute(f"ALTER TABLE {new}s RENAME CONSTRAINT {old}s_pkey TO {new}s_pkey")

    for table in ("cohort_milestones", "ledger_transactions"):
        op.alter_column(table, f"{old}_id", new_column_name=f"{new}_id")
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {table}_{old}_id_fkey TO {table}_{new}_id_fkey")

    for index_template in (
        "ix_{}s_number",
        "ix_{}s_status",
        "ix_cohort_milestones_{}_id",
        "ix_ledger_transactions_{}_id",
        "idx_char_resource_{}",
    ):
        op.execute(f"ALTER INDEX {index_template.format(old)} RENAME TO {index_template.format(new)}")


def upgrade() -> None:
    _rename("turn", "cycle")


def downgrade() -> None:
    _rename("cycle", "turn")
