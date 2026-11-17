"""Generated ancestry model from the local Wayfinder data snapshot."""

from typing import Any

from sqlalchemy import JSON, Boolean, Column, Integer, String
from sqlmodel import Field

from compendium.models.category import CategoryModel


class AncestryModel(CategoryModel, table=True):
    """Typed record for the Wayfinder ancestry category."""

    attribute: list[Any] = Field(
        default=None,
        sa_column=Column("attribute", JSON, nullable=True),
    )
    attribute_flaw: list[Any] | None = Field(
        default=None,
        sa_column=Column("attribute_flaw", JSON, nullable=True),
    )
    deity: list[Any] = Field(
        default=None,
        sa_column=Column("deity", JSON, nullable=True),
    )
    domain: list[Any] = Field(
        default=None,
        sa_column=Column("domain", JSON, nullable=True),
    )
    exclude_from_search: bool = Field(
        default=None,
        sa_column=Column("exclude_from_search", Boolean, nullable=True),
    )
    favored_weapon: list[Any] = Field(
        default=None,
        sa_column=Column("favored_weapon", JSON, nullable=True),
    )
    hp: int | None = Field(
        default=None,
        sa_column=Column("hp", Integer, nullable=True),
    )
    hp_raw: str = Field(
        default=None,
        sa_column=Column("hp_raw", String, nullable=True),
    )
    is_standard_ancestry_feat: bool = Field(
        default=None,
        sa_column=Column("is_standard_ancestry_feat", Boolean, nullable=True),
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
    search_markdown: str = Field(
        default=None,
        sa_column=Column("search_markdown", String, nullable=True),
    )
    size: list[Any] | None = Field(
        default=None,
        sa_column=Column("size", JSON, nullable=True),
    )
    size_id: list[Any] = Field(
        default=None,
        sa_column=Column("size_id", JSON, nullable=True),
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
    speed_markdown: str = Field(
        default=None,
        sa_column=Column("speed_markdown", String, nullable=True),
    )
    speed_raw: str = Field(
        default=None,
        sa_column=Column("speed_raw", String, nullable=True),
    )
    spoilers: str | None = Field(
        default=None,
        sa_column=Column("spoilers", String, nullable=True),
    )
    sub_document_id: list[Any] | None = Field(
        default=None,
        sa_column=Column("sub_document_id", JSON, nullable=True),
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
    weakness: dict[str, Any] = Field(
        default=None,
        sa_column=Column("weakness", JSON, nullable=True),
    )
