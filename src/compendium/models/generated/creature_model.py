"""Generated creature model from the local Wayfinder data snapshot."""

from typing import Any

from sqlalchemy import JSON, Boolean, Column, Integer, String
from sqlmodel import Field

from compendium.models.category import CategoryModel


class CreatureModel(CategoryModel, table=True):
    """Typed record for the Wayfinder creature category."""

    ac: int = Field(
        default=None,
        sa_column=Column("ac", Integer, nullable=True),
    )
    ac_scale: str = Field(
        default=None,
        sa_column=Column("ac_scale", String, nullable=True),
    )
    ac_scale_number: int = Field(
        default=None,
        sa_column=Column("ac_scale_number", Integer, nullable=True),
    )
    attack_bonus: list[Any] | None = Field(
        default=None,
        sa_column=Column("attack_bonus", JSON, nullable=True),
    )
    attack_bonus_scale: list[Any] | None = Field(
        default=None,
        sa_column=Column("attack_bonus_scale", JSON, nullable=True),
    )
    attack_bonus_scale_number: list[Any] | None = Field(
        default=None,
        sa_column=Column("attack_bonus_scale_number", JSON, nullable=True),
    )
    attribute: list[Any] = Field(
        default=None,
        sa_column=Column("attribute", JSON, nullable=True),
    )
    charisma: int = Field(
        default=None,
        sa_column=Column("charisma", Integer, nullable=True),
    )
    charisma_scale: str = Field(
        default=None,
        sa_column=Column("charisma_scale", String, nullable=True),
    )
    charisma_scale_number: int = Field(
        default=None,
        sa_column=Column("charisma_scale_number", Integer, nullable=True),
    )
    constitution: int = Field(
        default=None,
        sa_column=Column("constitution", Integer, nullable=True),
    )
    constitution_scale: str = Field(
        default=None,
        sa_column=Column("constitution_scale", String, nullable=True),
    )
    constitution_scale_number: int = Field(
        default=None,
        sa_column=Column("constitution_scale_number", Integer, nullable=True),
    )
    creature_ability: list[Any] | None = Field(
        default=None,
        sa_column=Column("creature_ability", JSON, nullable=True),
    )
    creature_family: str | None = Field(
        default=None,
        sa_column=Column("creature_family", String, nullable=True),
    )
    creature_family_markdown: str = Field(
        default=None,
        sa_column=Column("creature_family_markdown", String, nullable=True),
    )
    deity: list[Any] = Field(
        default=None,
        sa_column=Column("deity", JSON, nullable=True),
    )
    dexterity: int = Field(
        default=None,
        sa_column=Column("dexterity", Integer, nullable=True),
    )
    dexterity_scale: str = Field(
        default=None,
        sa_column=Column("dexterity_scale", String, nullable=True),
    )
    dexterity_scale_number: int = Field(
        default=None,
        sa_column=Column("dexterity_scale_number", Integer, nullable=True),
    )
    domain: list[Any] = Field(
        default=None,
        sa_column=Column("domain", JSON, nullable=True),
    )
    element: list[Any] | None = Field(
        default=None,
        sa_column=Column("element", JSON, nullable=True),
    )
    exclude_from_search: bool = Field(
        default=None,
        sa_column=Column("exclude_from_search", Boolean, nullable=True),
    )
    favored_weapon: list[Any] = Field(
        default=None,
        sa_column=Column("favored_weapon", JSON, nullable=True),
    )
    fortitude_save: int = Field(
        default=None,
        sa_column=Column("fortitude_save", Integer, nullable=True),
    )
    fortitude_save_scale: str = Field(
        default=None,
        sa_column=Column("fortitude_save_scale", String, nullable=True),
    )
    fortitude_save_scale_number: int = Field(
        default=None,
        sa_column=Column("fortitude_save_scale_number", Integer, nullable=True),
    )
    hardness: int | None = Field(
        default=None,
        sa_column=Column("hardness", Integer, nullable=True),
    )
    hardness_raw: str | None = Field(
        default=None,
        sa_column=Column("hardness_raw", String, nullable=True),
    )
    hp: int = Field(
        default=None,
        sa_column=Column("hp", Integer, nullable=True),
    )
    hp_raw: str = Field(
        default=None,
        sa_column=Column("hp_raw", String, nullable=True),
    )
    hp_scale: str = Field(
        default=None,
        sa_column=Column("hp_scale", String, nullable=True),
    )
    hp_scale_number: int = Field(
        default=None,
        sa_column=Column("hp_scale_number", Integer, nullable=True),
    )
    immunity: list[Any] | None = Field(
        default=None,
        sa_column=Column("immunity", JSON, nullable=True),
    )
    immunity_markdown: str | None = Field(
        default=None,
        sa_column=Column("immunity_markdown", String, nullable=True),
    )
    intelligence: int = Field(
        default=None,
        sa_column=Column("intelligence", Integer, nullable=True),
    )
    intelligence_scale: str = Field(
        default=None,
        sa_column=Column("intelligence_scale", String, nullable=True),
    )
    intelligence_scale_number: int = Field(
        default=None,
        sa_column=Column("intelligence_scale_number", Integer, nullable=True),
    )
    is_standard_ancestry_feat: bool = Field(
        default=None,
        sa_column=Column("is_standard_ancestry_feat", Boolean, nullable=True),
    )
    is_starship: bool = Field(
        default=None,
        sa_column=Column("is_starship", Boolean, nullable=True),
    )
    item: list[Any] | None = Field(
        default=None,
        sa_column=Column("item", JSON, nullable=True),
    )
    language: list[Any] | None = Field(
        default=None,
        sa_column=Column("language", JSON, nullable=True),
    )
    language_markdown: str = Field(
        default=None,
        sa_column=Column("language_markdown", String, nullable=True),
    )
    legacy_id: list[Any] = Field(
        default=None,
        sa_column=Column("legacy_id", JSON, nullable=True),
    )
    legacy_name: list[Any] = Field(
        default=None,
        sa_column=Column("legacy_name", JSON, nullable=True),
    )
    level: int = Field(
        default=None,
        sa_column=Column("level", Integer, nullable=True),
    )
    npc: bool = Field(
        default=None,
        sa_column=Column("npc", Boolean, nullable=True),
    )
    perception: int = Field(
        default=None,
        sa_column=Column("perception", Integer, nullable=True),
    )
    perception_scale: str = Field(
        default=None,
        sa_column=Column("perception_scale", String, nullable=True),
    )
    perception_scale_number: int = Field(
        default=None,
        sa_column=Column("perception_scale_number", Integer, nullable=True),
    )
    pfs: str | None = Field(
        default=None,
        sa_column=Column("pfs", String, nullable=True),
    )
    primary_source_category: str = Field(
        default=None,
        sa_column=Column("primary_source_category", String, nullable=True),
    )
    primary_source_group: str | None = Field(
        default=None,
        sa_column=Column("primary_source_group", String, nullable=True),
    )
    primary_source_raw: str = Field(
        default=None,
        sa_column=Column("primary_source_raw", String, nullable=True),
    )
    rarity: str = Field(
        default=None,
        sa_column=Column("rarity", String, nullable=True),
    )
    rarity_id: int = Field(
        default=None,
        sa_column=Column("rarity_id", Integer, nullable=True),
    )
    reflex_save: int = Field(
        default=None,
        sa_column=Column("reflex_save", Integer, nullable=True),
    )
    reflex_save_scale: str = Field(
        default=None,
        sa_column=Column("reflex_save_scale", String, nullable=True),
    )
    reflex_save_scale_number: int = Field(
        default=None,
        sa_column=Column("reflex_save_scale_number", Integer, nullable=True),
    )
    release_date: str = Field(
        default=None,
        sa_column=Column("release_date", String, nullable=True),
    )
    remaster_id: list[Any] = Field(
        default=None,
        sa_column=Column("remaster_id", JSON, nullable=True),
    )
    resistance: dict[str, Any] = Field(
        default=None,
        sa_column=Column("resistance", JSON, nullable=True),
    )
    resistance_markdown: str | None = Field(
        default=None,
        sa_column=Column("resistance_markdown", String, nullable=True),
    )
    resistance_raw: str | None = Field(
        default=None,
        sa_column=Column("resistance_raw", String, nullable=True),
    )
    sanctification: list[Any] = Field(
        default=None,
        sa_column=Column("sanctification", JSON, nullable=True),
    )
    search_markdown: str = Field(
        default=None,
        sa_column=Column("search_markdown", String, nullable=True),
    )
    sense: str | None = Field(
        default=None,
        sa_column=Column("sense", String, nullable=True),
    )
    sense_markdown: str | None = Field(
        default=None,
        sa_column=Column("sense_markdown", String, nullable=True),
    )
    size: list[Any] = Field(
        default=None,
        sa_column=Column("size", JSON, nullable=True),
    )
    size_id: list[Any] = Field(
        default=None,
        sa_column=Column("size_id", JSON, nullable=True),
    )
    skill: list[Any] | None = Field(
        default=None,
        sa_column=Column("skill", JSON, nullable=True),
    )
    skill_markdown: str = Field(
        default=None,
        sa_column=Column("skill_markdown", String, nullable=True),
    )
    skill_mod: dict[str, Any] = Field(
        default=None,
        sa_column=Column("skill_mod", JSON, nullable=True),
    )
    source: list[Any] = Field(
        default=None,
        sa_column=Column("source", JSON, nullable=True),
    )
    source_category: list[Any] = Field(
        default=None,
        sa_column=Column("source_category", JSON, nullable=True),
    )
    source_group: list[Any] | None = Field(
        default=None,
        sa_column=Column("source_group", JSON, nullable=True),
    )
    source_markdown: str = Field(
        default=None,
        sa_column=Column("source_markdown", String, nullable=True),
    )
    source_raw: list[Any] = Field(
        default=None,
        sa_column=Column("source_raw", JSON, nullable=True),
    )
    speed: dict[str, Any] = Field(
        default=None,
        sa_column=Column("speed", JSON, nullable=True),
    )
    speed_markdown: str | None = Field(
        default=None,
        sa_column=Column("speed_markdown", String, nullable=True),
    )
    speed_raw: str | None = Field(
        default=None,
        sa_column=Column("speed_raw", String, nullable=True),
    )
    spell: list[Any] | None = Field(
        default=None,
        sa_column=Column("spell", JSON, nullable=True),
    )
    spell_markdown: str = Field(
        default=None,
        sa_column=Column("spell_markdown", String, nullable=True),
    )
    spoilers: str | None = Field(
        default=None,
        sa_column=Column("spoilers", String, nullable=True),
    )
    stealth: str | None = Field(
        default=None,
        sa_column=Column("stealth", String, nullable=True),
    )
    strength: int = Field(
        default=None,
        sa_column=Column("strength", Integer, nullable=True),
    )
    strength_scale: str = Field(
        default=None,
        sa_column=Column("strength_scale", String, nullable=True),
    )
    strength_scale_number: int = Field(
        default=None,
        sa_column=Column("strength_scale_number", Integer, nullable=True),
    )
    strike_damage_average: list[Any] | None = Field(
        default=None,
        sa_column=Column("strike_damage_average", JSON, nullable=True),
    )
    strike_damage_scale: list[Any] | None = Field(
        default=None,
        sa_column=Column("strike_damage_scale", JSON, nullable=True),
    )
    strike_damage_scale_number: list[Any] | None = Field(
        default=None,
        sa_column=Column("strike_damage_scale_number", JSON, nullable=True),
    )
    strongest_save: list[Any] = Field(
        default=None,
        sa_column=Column("strongest_save", JSON, nullable=True),
    )
    sub_document_id: list[Any] | None = Field(
        default=None,
        sa_column=Column("sub_document_id", JSON, nullable=True),
    )
    summary: str | None = Field(
        default=None,
        sa_column=Column("summary", String, nullable=True),
    )
    summary_markdown: str | None = Field(
        default=None,
        sa_column=Column("summary_markdown", String, nullable=True),
    )
    tradition: list[Any] = Field(
        default=None,
        sa_column=Column("tradition", JSON, nullable=True),
    )
    tradition_markdown: str = Field(
        default=None,
        sa_column=Column("tradition_markdown", String, nullable=True),
    )
    trait: list[Any] = Field(
        default=None,
        sa_column=Column("trait", JSON, nullable=True),
    )
    trait_group: list[Any] = Field(
        default=None,
        sa_column=Column("trait_group", JSON, nullable=True),
    )
    trait_markdown: str = Field(
        default=None,
        sa_column=Column("trait_markdown", String, nullable=True),
    )
    trait_raw: list[Any] = Field(
        default=None,
        sa_column=Column("trait_raw", JSON, nullable=True),
    )
    vision: str | None = Field(
        default=None,
        sa_column=Column("vision", String, nullable=True),
    )
    weakest_save: list[Any] = Field(
        default=None,
        sa_column=Column("weakest_save", JSON, nullable=True),
    )
    weakness: dict[str, Any] = Field(
        default=None,
        sa_column=Column("weakness", JSON, nullable=True),
    )
    weakness_markdown: str | None = Field(
        default=None,
        sa_column=Column("weakness_markdown", String, nullable=True),
    )
    weakness_raw: str | None = Field(
        default=None,
        sa_column=Column("weakness_raw", String, nullable=True),
    )
    will_save: int = Field(
        default=None,
        sa_column=Column("will_save", Integer, nullable=True),
    )
    will_save_scale: str = Field(
        default=None,
        sa_column=Column("will_save_scale", String, nullable=True),
    )
    will_save_scale_number: int = Field(
        default=None,
        sa_column=Column("will_save_scale_number", Integer, nullable=True),
    )
    wisdom: int = Field(
        default=None,
        sa_column=Column("wisdom", Integer, nullable=True),
    )
    wisdom_scale: str = Field(
        default=None,
        sa_column=Column("wisdom_scale", String, nullable=True),
    )
    wisdom_scale_number: int = Field(
        default=None,
        sa_column=Column("wisdom_scale_number", Integer, nullable=True),
    )
