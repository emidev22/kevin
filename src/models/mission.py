"""Mission announcements and player slots within a campaign cycle."""

from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlmodel import Field

from src.models.base import BaseTable


class Mission(BaseTable, table=True):
    """One GM assignment and its persistent Discord announcement."""

    __table_args__ = (
        CheckConstraint("capacity BETWEEN 1 AND 25", name="ck_mission_capacity"),
        UniqueConstraint("id", "cycle_id", name="uq_mission_cycle"),
    )

    cycle_id: UUID = Field(foreign_key="cycles.id", index=True)
    cohort_id: UUID = Field(foreign_key="cohorts.id")
    gm_discord_id: int = Field(sa_type=BigInteger)
    title: str
    hook: str
    capacity: int
    cancelled: bool = False
    announcement_id: int | None = Field(default=None, sa_type=BigInteger, unique=True)
    thread_id: int | None = Field(default=None, sa_type=BigInteger)


class MissionSlot(BaseTable, table=True):
    """A player's current signup, independent of character replacement."""

    __table_args__ = (
        ForeignKeyConstraint(["mission_id", "cycle_id"], ["missions.id", "missions.cycle_id"]),
        UniqueConstraint("cycle_id", "player_id", name="uq_mission_slot_cycle_player"),
    )

    mission_id: UUID = Field(index=True)
    cycle_id: UUID
    player_id: UUID = Field(foreign_key="players.id")
