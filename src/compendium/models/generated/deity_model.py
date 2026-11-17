"""Generated deity model from the local Wayfinder data snapshot."""

from typing import Any

from sqlalchemy import JSON, Boolean, Column, Integer, String
from sqlmodel import Field

from compendium.models.category import CategoryModel


class DeityModel(CategoryModel, table=True):
    """Typed record for the Wayfinder deity category."""

    anathema: str = Field(
        default=None,
        sa_column=Column("anathema", String, nullable=True),
    )
    area_of_concern: list[Any] | None = Field(
        default=None,
        sa_column=Column("area_of_concern", JSON, nullable=True),
    )
    area_of_concern_raw: str | None = Field(
        default=None,
        sa_column=Column("area_of_concern_raw", String, nullable=True),
    )
    attribute: list[Any] = Field(
        default=None,
        sa_column=Column("attribute", JSON, nullable=True),
    )
    cleric_spell: list[Any] | None = Field(
        default=None,
        sa_column=Column("cleric_spell", JSON, nullable=True),
    )
    deity: list[Any] = Field(
        default=None,
        sa_column=Column("deity", JSON, nullable=True),
    )
    deity_category: str = Field(
        default=None,
        sa_column=Column("deity_category", String, nullable=True),
    )
    deity_category_markdown: str = Field(
        default=None,
        sa_column=Column("deity_category_markdown", String, nullable=True),
    )
    deity_category_order: str = Field(
        default=None,
        sa_column=Column("deity_category_order", String, nullable=True),
    )
    divine_font: list[Any] | None = Field(
        default=None,
        sa_column=Column("divine_font", JSON, nullable=True),
    )
    divine_font_markdown: str = Field(
        default=None,
        sa_column=Column("divine_font_markdown", String, nullable=True),
    )
    domain: list[Any] = Field(
        default=None,
        sa_column=Column("domain", JSON, nullable=True),
    )
    domain_alternate_markdown: str = Field(
        default=None,
        sa_column=Column("domain_alternate_markdown", String, nullable=True),
    )
    domain_markdown: str = Field(
        default=None,
        sa_column=Column("domain_markdown", String, nullable=True),
    )
    domain_primary: list[Any] | None = Field(
        default=None,
        sa_column=Column("domain_primary", JSON, nullable=True),
    )
    domain_primary_markdown: str = Field(
        default=None,
        sa_column=Column("domain_primary_markdown", String, nullable=True),
    )
    edict: str = Field(
        default=None,
        sa_column=Column("edict", String, nullable=True),
    )
    epithet: str | None = Field(
        default=None,
        sa_column=Column("epithet", String, nullable=True),
    )
    exclude_from_search: bool = Field(
        default=None,
        sa_column=Column("exclude_from_search", Boolean, nullable=True),
    )
    favored_weapon: list[Any] = Field(
        default=None,
        sa_column=Column("favored_weapon", JSON, nullable=True),
    )
    favored_weapon_markdown: str = Field(
        default=None,
        sa_column=Column("favored_weapon_markdown", String, nullable=True),
    )
    is_standard_ancestry_feat: bool = Field(
        default=None,
        sa_column=Column("is_standard_ancestry_feat", Boolean, nullable=True),
    )
    legacy_id: list[Any] = Field(
        default=None,
        sa_column=Column("legacy_id", JSON, nullable=True),
    )
    legacy_name: list[Any] = Field(
        default=None,
        sa_column=Column("legacy_name", JSON, nullable=True),
    )
    level: Any | None = Field(
        default=None,
        sa_column=Column("level", JSON, nullable=True),
    )
    pfs: str = Field(
        default=None,
        sa_column=Column("pfs", String, nullable=True),
    )
    primary_source_category: str = Field(
        default=None,
        sa_column=Column("primary_source_category", String, nullable=True),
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
    sanctification: list[Any] = Field(
        default=None,
        sa_column=Column("sanctification", JSON, nullable=True),
    )
    sanctification_raw: str = Field(
        default=None,
        sa_column=Column("sanctification_raw", String, nullable=True),
    )
    search_markdown: str = Field(
        default=None,
        sa_column=Column("search_markdown", String, nullable=True),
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
    spell: list[Any] | None = Field(
        default=None,
        sa_column=Column("spell", JSON, nullable=True),
    )
    spell_markdown: str = Field(
        default=None,
        sa_column=Column("spell_markdown", String, nullable=True),
    )
    summary: str = Field(
        default=None,
        sa_column=Column("summary", String, nullable=True),
    )
    summary_markdown: str = Field(
        default=None,
        sa_column=Column("summary_markdown", String, nullable=True),
    )
    tradition: list[Any] = Field(
        default=None,
        sa_column=Column("tradition", JSON, nullable=True),
    )
    trait: list[Any] = Field(
        default=None,
        sa_column=Column("trait", JSON, nullable=True),
    )
    trait_group: list[Any] = Field(
        default=None,
        sa_column=Column("trait_group", JSON, nullable=True),
    )
    weakness: dict[str, Any] = Field(
        default=None,
        sa_column=Column("weakness", JSON, nullable=True),
    )
