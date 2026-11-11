"""Character skill and lore database models with dynamic SF2e Remaster calculations."""

import re
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import AutoString, Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character


class SkillType(StrEnum):
    """Classifies standard core skills vs custom lore knowledge."""

    CORE = "core"
    LORE = "lore"


class ProficiencyRank(int):
    """SF2e / PF2e Remaster Proficiency Ranks (0=U, 1=T, 2=E, 3=M, 4=L)."""

    UNTRAINED = 0
    TRAINED = 1
    EXPERT = 2
    MASTER = 3
    LEGENDARY = 4

    @classmethod
    def bonus(cls, rank_val: int, level: int, has_untrained_improvisation: bool = False) -> int:
        """Calculates proficiency bonus based on character level and Untrained Improvisation."""
        if rank_val == 0:
            if not has_untrained_improvisation:
                return 0
            if level >= 7:
                return level
            elif level >= 5:
                return level - 1
            else:
                return max(0, level - 2)

        tier_multipliers = {1: 2, 2: 4, 3: 6, 4: 8}
        if rank_val not in tier_multipliers:
            raise ValueError(f"Invalid proficiency rank: {rank_val}")
        return level + tier_multipliers[rank_val]


SKILL_ATTRIBUTES: dict[str, str] = {
    "acrobatics": "dex",
    "arcana": "int",
    "athletics": "str",
    "crafting": "int",
    "deception": "cha",
    "diplomacy": "cha",
    "intimidation": "cha",
    "medicine": "wis",
    "nature": "wis",
    "occultism": "int",
    "performance": "cha",
    "religion": "wis",
    "society": "int",
    "stealth": "dex",
    "survival": "wis",
    "thievery": "dex",
}


def slugify_skill(name: str) -> str:
    """Normalizes any skill or lore string into a clean snake_case slug."""
    slug = re.sub(r"[^\w\s-]", "", name).strip().lower()
    return re.sub(r"[-\s]+", "_", slug)


class CharacterSkill(BaseTable, table=True):
    """Normalized database entity for a character's core skills and custom lores."""

    __table_args__ = (
        CheckConstraint("rank BETWEEN 0 AND 4", name="ck_character_skills_rank_range"),
        UniqueConstraint("character_id", "slug", name="uq_character_skills_character_slug"),
    )

    character_id: UUID = Field(foreign_key="characters.id", index=True, nullable=False)

    slug: str = Field(index=True, nullable=False)
    display_name: str = Field(nullable=False)
    skill_type: SkillType = Field(default=SkillType.CORE, sa_type=AutoString, nullable=False)

    rank: int = Field(default=0, nullable=False)  # 0=U, 1=T, 2=E, 3=M, 4=L
    item_bonus: int = Field(default=0, nullable=False)

    # sa_type=AutoString avoids the issubclass(type_, Enum) bug with UnionType/Optional
    attribute_override: str | None = Field(default=None, sa_type=AutoString)

    has_untrained_improvisation: bool = Field(default=False, nullable=False)

    # String forward reference avoids runtime lookup failure
    character: Mapped[Character] = Relationship(back_populates="skill_entries")


def build_default_core_skills(character_id: UUID) -> list[CharacterSkill]:
    """Build all standard core skill rows at untrained proficiency."""
    return [
        CharacterSkill(
            character_id=character_id,
            slug=slug,
            display_name=slug.replace("_", " ").title(),
            skill_type=SkillType.CORE,
            rank=ProficiencyRank.UNTRAINED,
        )
        for slug in SKILL_ATTRIBUTES
    ]


class CalculatedSkill:
    """Read-only presentation object representing an evaluated skill check."""

    def __init__(self, skill: CharacterSkill, character: Character) -> None:
        self.slug = skill.slug
        self.display_name = skill.display_name
        self.skill_type = skill.skill_type
        self.rank = skill.rank
        self.item_bonus = skill.item_bonus
        self.has_untrained_improvisation = skill.has_untrained_improvisation

        attr_key = skill.attribute_override or SKILL_ATTRIBUTES.get(self.slug, "int")
        attr_mod = getattr(character.attributes, f"{attr_key}_mod", 0) if character.attributes else 0

        prof_bonus = ProficiencyRank.bonus(
            rank_val=self.rank,
            level=character.level,
            has_untrained_improvisation=self.has_untrained_improvisation,
        )

        self.bonus: int = attr_mod + prof_bonus + self.item_bonus


class SkillAccessor:
    """Provides intuitive dot and bracket notation for accessing character skills."""

    def __init__(self, character: Character) -> None:
        self._character = character
        self._skills_by_slug: dict[str, CalculatedSkill] = {}
        self._core_skills: list[CalculatedSkill] = []
        self._lore_skills: list[CalculatedSkill] = []

        for skill in character.skill_entries:
            calc = CalculatedSkill(skill, character)
            self._skills_by_slug[skill.slug] = calc

            if skill.skill_type == SkillType.LORE:
                self._lore_skills.append(calc)
                if not skill.slug.endswith("_lore"):
                    self._skills_by_slug[f"{skill.slug}_lore"] = calc
            else:
                self._core_skills.append(calc)

    def __getitem__(self, name: str) -> CalculatedSkill:
        """Provide dictionary-style access to character skills."""
        slug = slugify_skill(name)
        if slug in self._skills_by_slug:
            return self._skills_by_slug[slug]
        raise KeyError(f"Skill or Lore '{name}' not found on character.")

    def __getattr__(self, name: str) -> CalculatedSkill:
        """Provide attribute-style access to character skills."""
        try:
            return self[name]
        except KeyError as e:
            raise AttributeError(f"Skill '{name}' not found on character.") from e

    @property
    def core(self) -> list[CalculatedSkill]:
        """Return a list of the character's core skills."""
        return self._core_skills

    @property
    def lores(self) -> list[CalculatedSkill]:
        """Return a list of the character's lore skills."""
        return self._lore_skills
