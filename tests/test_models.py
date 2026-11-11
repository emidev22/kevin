from uuid import uuid4

import pytest
from sqlalchemy import UniqueConstraint

from src.models.attributes import CharacterAttributes
from src.models.character import Character
from src.models.skills import CharacterSkill, ProficiencyRank, SkillType


def make_character_with_skill(skill_type: SkillType, slug: str) -> Character:
    skill = CharacterSkill(
        character_id=uuid4(),
        slug=slug,
        display_name=slug.replace("_", " ").title(),
        skill_type=skill_type,
    )
    return Character(
        player_id=uuid4(),
        cohort_id=uuid4(),
        name="Test Character",
        skill_entries=[skill],
    )


def test_attributes_table_uses_snake_case_name() -> None:
    assert CharacterAttributes.__tablename__ == "character_attributes"
    assert {"id", "created_at", "character_id"}.issubset(CharacterAttributes.__table__.columns.keys())
    assert list(CharacterAttributes.__table__.primary_key.columns.keys()) == ["id"]
    assert any(
        isinstance(constraint, UniqueConstraint) and [column.name for column in constraint.columns] == ["character_id"]
        for constraint in CharacterAttributes.__table__.constraints
    )


def test_invalid_proficiency_rank_is_rejected() -> None:
    with pytest.raises(ValueError, match="Invalid proficiency rank"):
        ProficiencyRank.bonus(rank_val=5, level=1)


def test_lore_alias_does_not_resolve_to_core_skill() -> None:
    character = make_character_with_skill(SkillType.CORE, "medicine")

    with pytest.raises(KeyError):
        character.skills["medicine_lore"]


def test_lore_alias_resolves_to_lore_skill() -> None:
    character = make_character_with_skill(SkillType.LORE, "piloting")

    assert character.skills["piloting_lore"].skill_type == SkillType.LORE
