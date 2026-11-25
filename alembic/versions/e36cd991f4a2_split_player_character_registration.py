"""Separate player provisioning, character provisioning, and ledger ownership."""

import sqlalchemy as sa
from alembic import op

revision = "e36cd991f4a2"
down_revision = "f2dc089b17d0"
branch_labels = None
depends_on = None


def upgrade():
    for column in ("foundry_user_id", "foundry_folder_id"):
        op.add_column("players", sa.Column(column, sa.String(), unique=True))
    op.add_column("characters", sa.Column("foundry_actor_id", sa.String(), unique=True))
    op.add_column("characters", sa.Column("ledger_thread_id", sa.BigInteger(), unique=True))
    op.alter_column("characters", "class_name", nullable=True)
    op.alter_column("characters", "species", nullable=True)
    op.add_column("registrations", sa.Column("is_character", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column("registrations", "is_character", server_default=None)
    op.add_column("registrations", sa.Column("character_id", sa.Uuid(), sa.ForeignKey("characters.id"), unique=True))
    op.execute("""
        UPDATE players AS p SET foundry_user_id = r.foundry_user_id, foundry_folder_id = r.foundry_folder_id
        FROM registrations AS r
        WHERE r.discord_id = p.discord_id AND r.state = 'approved' AND r.provisioned
    """)
    op.execute("""
        UPDATE characters AS c SET ledger_thread_id = p.ledger_thread_id
        FROM players AS p WHERE c.player_id = p.id AND c.status = 'active'
    """)
    op.drop_column("players", "ledger_thread_id")


def downgrade():
    op.add_column("players", sa.Column("ledger_thread_id", sa.BigInteger(), unique=True))
    op.execute("""
        UPDATE players AS p SET ledger_thread_id = c.ledger_thread_id
        FROM characters AS c WHERE c.player_id = p.id AND c.status = 'active'
    """)
    op.execute("UPDATE characters SET class_name = 'Envoy' WHERE class_name IS NULL")
    op.execute("UPDATE characters SET species = '' WHERE species IS NULL")
    op.alter_column("characters", "class_name", nullable=False)
    op.alter_column("characters", "species", nullable=False)
    op.drop_column("characters", "ledger_thread_id")
    op.drop_column("characters", "foundry_actor_id")
    op.drop_column("players", "foundry_folder_id")
    op.drop_column("players", "foundry_user_id")
    op.drop_column("registrations", "character_id")
    op.drop_column("registrations", "is_character")
