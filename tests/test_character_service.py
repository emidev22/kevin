from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.models.attributes import CharacterAttributes
from src.models.character import CharacterClass
from src.services.character_service import CharacterService


@pytest.mark.asyncio
async def test_create_character_initializes_default_attributes() -> None:
    result = MagicMock()
    result.one.return_value = MagicMock()
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    await CharacterService.create_character(
        session,
        player_id=uuid4(),
        cohort_id=uuid4(),
        name="Test Character",
        class_name=CharacterClass.OPERATIVE,
        species="Human",
    )

    created_character = session.add.call_args.args[0]
    assert isinstance(created_character.attributes, CharacterAttributes)
    assert created_character.attributes.character_id == created_character.id
    assert created_character.attributes.str_mod == 0
    assert created_character.class_name == CharacterClass.OPERATIVE
    assert created_character.species == "Human"
