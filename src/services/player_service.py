"""Player model orchestrator: handles queries and database persistence for players."""

from typing import TYPE_CHECKING

from sqlalchemy.orm import selectinload
from sqlmodel import select

from src.models.character import Character, CharacterStatus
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
    async def get_active_character(session: AsyncSession, player_id: UUID) -> Character | None:
        """Fetches a player's active character with its cohort eagerly loaded."""
        stmt = (
            select(Character)
            .where(Character.player_id == player_id, Character.status == CharacterStatus.ACTIVE)
            .options(selectinload(Character.cohort))
        )
        return (await session.exec(stmt)).first()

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
