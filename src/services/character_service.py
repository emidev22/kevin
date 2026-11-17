"""Character creation and retrieval operations."""

from typing import TYPE_CHECKING

from sqlalchemy.orm import selectinload
from sqlmodel import select

from src.models.attributes import CharacterAttributes
from src.models.character import Character, CharacterClass
from src.models.skills import build_default_core_skills

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


class CharacterService:
    """Orchestrates database operations for characters."""

    @staticmethod
    async def create_character(
        session: AsyncSession,
        player_id: UUID,
        cohort_id: UUID,
        name: str,
        class_name: CharacterClass,
        species: str,
    ) -> Character:
        """Create a character with every standard core skill initially untrained."""
        character = Character(
            player_id=player_id,
            cohort_id=cohort_id,
            name=name,
            class_name=class_name,
            species=species,
        )
        character.attributes = CharacterAttributes(character_id=character.id)
        character.skill_entries = build_default_core_skills(character.id)

        session.add(character)
        await session.commit()

        stmt = (
            select(Character)
            .where(Character.id == character.id)
            .options(
                selectinload(Character.skill_entries),
                selectinload(Character.cohort),
                selectinload(Character.attributes),
            )
        )
        return (await session.exec(stmt)).one()
