"""Cohort model orchestrator: handles queries and database persistence for cohorts."""

from typing import TYPE_CHECKING

from sqlmodel import col, func, select

from src.models.cohort import Cohort
from src.models.player import Player

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


class CohortService:
    """Orchestrates database operations for Cohort entities."""

    @staticmethod
    async def get_default_cohort(session: AsyncSession) -> Cohort | None:
        """Fetches the default Vanguard cohort."""
        stmt = select(Cohort).where(Cohort.name == "Vanguard")
        return (await session.exec(stmt)).first()

    @staticmethod
    async def get_cohort_by_name(session: AsyncSession, name: str) -> Cohort | None:
        """Fetches a cohort by case-insensitive name."""
        stmt = select(Cohort).where(func.lower(col(Cohort.name)) == name.lower())
        return (await session.exec(stmt)).first()

    @staticmethod
    async def list_matching_cohort_names(session: AsyncSession, current: str) -> list[str]:
        """Fetches up to 25 cohort names matching an autocomplete query."""
        escaped_current = current.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = (
            select(Cohort.name)
            .where(col(Cohort.name).ilike(f"%{escaped_current}%", escape="\\"))
            .order_by(col(Cohort.name).asc())
            .limit(25)
        )
        return list((await session.exec(stmt)).all())

    @staticmethod
    async def list_cohorts(session: AsyncSession) -> list[Cohort]:
        """Lists all available cohorts."""
        stmt = select(Cohort).order_by(col(Cohort.level).asc())
        return list((await session.exec(stmt)).all())

    @staticmethod
    async def list_cohorts_with_player_counts(session: AsyncSession) -> list[tuple[Cohort, int]]:
        """Lists each cohort with its number of registered players."""
        stmt = (
            select(Cohort, func.count(col(Player.id)))
            .outerjoin(Player, col(Player.cohort_id) == col(Cohort.id))
            .group_by(col(Cohort.id))
            .order_by(col(Cohort.level).asc(), col(Cohort.name).asc())
        )
        return list((await session.exec(stmt)).all())

    @staticmethod
    async def count_players_in_cohort(session: AsyncSession, cohort_id: UUID) -> int:
        """Returns the number of registered players in a cohort."""
        stmt = select(func.count(col(Player.id))).where(col(Player.cohort_id) == cohort_id)
        return (await session.exec(stmt)).one()
