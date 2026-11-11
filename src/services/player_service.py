"""Player model orchestrator: handles queries and database persistence for players."""

from typing import TYPE_CHECKING

from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from src.models.cohort import Cohort
from src.models.player import Player

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


class PlayerService:
    """Orchestrates database operations for Player entities."""

    @staticmethod
    async def get_by_discord_id(session: AsyncSession, discord_id: int) -> Player | None:
        """Fetches a player by Discord ID with their cohort eagerly loaded."""
        stmt = select(Player).where(Player.discord_id == discord_id).options(selectinload(Player.cohort))
        return (await session.exec(stmt)).first()

    @staticmethod
    async def get_default_cohort(session: AsyncSession) -> Cohort | None:
        """Fetches the default Vanguard cohort."""
        stmt = select(Cohort).where(Cohort.name == "Vanguard")
        return (await session.exec(stmt)).first()

    @staticmethod
    async def list_cohorts(session: AsyncSession) -> list[Cohort]:
        """Lists all available cohorts."""
        stmt = select(Cohort).order_by(col(Cohort.level).asc())
        return list((await session.exec(stmt)).all())

    @staticmethod
    async def create_player(
        session: AsyncSession,
        discord_id: int,
        player_name: str,
        cohort_id: UUID,
    ) -> Player:
        """Persists a new player record."""
        player = Player(
            discord_id=discord_id,
            player_name=player_name,
            cohort_id=cohort_id,
        )
        session.add(player)
        await session.commit()
        await session.refresh(player)
        return player
