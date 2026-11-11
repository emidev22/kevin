from uuid import uuid4

import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import SQLModel

from src.models.attributes import CharacterAttributes
from src.models.character import Character
from src.models.cohort import MAX_LEVEL, MIN_LEVEL, Cohort, CohortMilestone
from src.models.skills import SKILL_ATTRIBUTES, CharacterSkill, ProficiencyRank, SkillType, build_default_core_skills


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
    table = SQLModel.metadata.tables[CharacterAttributes.__tablename__]
    assert {"id", "created_at", "character_id"}.issubset(table.columns.keys())
    assert list(table.primary_key.columns.keys()) == ["id"]
    assert any(
        isinstance(constraint, UniqueConstraint) and [column.name for column in constraint.columns] == ["character_id"]
        for constraint in table.constraints
    )


def test_invalid_proficiency_rank_is_rejected() -> None:
    with pytest.raises(ValueError, match="Invalid proficiency rank"):
        ProficiencyRank.bonus(rank_val=5, level=1)


def test_default_core_skills_include_every_standard_skill_as_untrained() -> None:
    character_id = uuid4()

    skills = build_default_core_skills(character_id)

    assert {skill.slug for skill in skills} == set(SKILL_ATTRIBUTES)
    assert len(skills) == len(SKILL_ATTRIBUTES)
    assert all(skill.character_id == character_id for skill in skills)
    assert all(skill.skill_type == SkillType.CORE for skill in skills)
    assert all(skill.rank == ProficiencyRank.UNTRAINED for skill in skills)


def test_cohort_level_constraints_use_configured_bounds() -> None:
    assert (MIN_LEVEL, MAX_LEVEL) == (1, 20)
    cohort_table = SQLModel.metadata.tables[Cohort.__tablename__]
    milestone_table = SQLModel.metadata.tables[CohortMilestone.__tablename__]
    assert any(
        "level BETWEEN 1 AND 20" in str(constraint.sqltext)
        for constraint in cohort_table.constraints
        if isinstance(constraint, CheckConstraint)
    )
    assert any(
        "reached_level BETWEEN 1 AND 20" in str(constraint.sqltext)
        for constraint in milestone_table.constraints
        if isinstance(constraint, CheckConstraint)
    )


def test_lore_alias_does_not_resolve_to_core_skill() -> None:
    character = make_character_with_skill(SkillType.CORE, "medicine")

    with pytest.raises(KeyError):
        character.skills["medicine_lore"]


def test_lore_alias_resolves_to_lore_skill() -> None:
    character = make_character_with_skill(SkillType.LORE, "piloting")

    assert character.skills["piloting_lore"].skill_type == SkillType.LORE
