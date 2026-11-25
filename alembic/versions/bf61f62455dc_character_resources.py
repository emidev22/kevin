"""Add shared resource balances and Discord interaction deduplication."""

import sqlalchemy as sa
from alembic import op

revision = "bf61f62455dc"
down_revision = "e36cd991f4a2"
branch_labels = None
depends_on = None


def upgrade():
    for resource in ("downtime", "upbs"):
        op.add_column("characters", sa.Column(resource, sa.Integer(), server_default="0", nullable=False))
        op.create_check_constraint(f"ck_characters_{resource}_nonnegative", "characters", f"{resource} >= 0")
        op.alter_column("characters", resource, server_default=None)
    op.execute("""
        UPDATE characters AS c SET downtime = COALESCE((
            SELECT SUM(t.amount) FROM ledger_transactions AS t
            WHERE t.character_id = c.id AND t.resource = 'downtime'
        ), 0)
    """)
    op.create_check_constraint("ck_characters_credits_nonnegative", "characters", "credits >= 0")
    op.alter_column("ledger_transactions", "turn_id", nullable=True)
    op.add_column("ledger_transactions", sa.Column("interaction_id", sa.BigInteger()))
    op.create_index(
        "uq_ledger_interaction_character", "ledger_transactions", ["interaction_id", "character_id"], unique=True
    )


def downgrade():
    op.alter_column("ledger_transactions", "turn_id", nullable=False)
    op.drop_index("uq_ledger_interaction_character", table_name="ledger_transactions")
    op.drop_column("ledger_transactions", "interaction_id")
    for resource in ("credits", "downtime", "upbs"):
        op.drop_constraint(f"ck_characters_{resource}_nonnegative", "characters", type_="check")
    op.drop_column("characters", "upbs")
    op.drop_column("characters", "downtime")
