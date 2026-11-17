"""Character registration use case."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from src.services.character_service import CharacterService
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.models.character import Character, CharacterClass


class CharacterRegistrationError(StrEnum):
    """Expected reasons a character registration can be rejected."""

    PLAYER_NOT_REGISTERED = "player_not_registered"
    ACTIVE_CHARACTER_EXISTS = "active_character_exists"


async def register_character(
    session: AsyncSession,
    discord_id: int,
    name: str,
    class_name: CharacterClass,
    species: str,
) -> Character | CharacterRegistrationError:
    """Register a character for a player using their current cohort."""
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if player is None:
        return CharacterRegistrationError.PLAYER_NOT_REGISTERED

    active_character = await PlayerService.get_active_character(session, player.id)
    if active_character is not None:
        return CharacterRegistrationError.ACTIVE_CHARACTER_EXISTS

    return await CharacterService.create_character(
        session,
        player_id=player.id,
        cohort_id=player.cohort_id,
        name=name,
        class_name=class_name,
        species=species,
    )
