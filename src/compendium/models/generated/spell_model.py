"""Generated spell model from the local Wayfinder data snapshot."""

from typing import Any

from sqlalchemy import JSON, Boolean, Column, Integer, String
from sqlmodel import Field

from compendium.models.category import CategoryModel


class SpellModel(CategoryModel, table=True):
    """Typed record for the Wayfinder spell category."""

    actions: str | None = Field(
        default=None,
        sa_column=Column("actions", String, nullable=True),
    )
    actions_number: int | None = Field(
        default=None,
        sa_column=Column("actions_number", Integer, nullable=True),
    )
    area: list[Any] | None = Field(
        default=None,
        sa_column=Column("area", JSON, nullable=True),
    )
    area_markdown: str | None = Field(
        default=None,
        sa_column=Column("area_markdown", String, nullable=True),
    )
    area_raw: str | None = Field(
        default=None,
        sa_column=Column("area_raw", String, nullable=True),
    )
    area_type: list[Any] | None = Field(
        default=None,
        sa_column=Column("area_type", JSON, nullable=True),
    )
    attribute: list[Any] = Field(
        default=None,
        sa_column=Column("attribute", JSON, nullable=True),
    )
    cost: str | None = Field(
        default=None,
        sa_column=Column("cost", String, nullable=True),
    )
    cost_markdown: str | None = Field(
        default=None,
        sa_column=Column("cost_markdown", String, nullable=True),
    )
    deity: list[Any] = Field(
        default=None,
        sa_column=Column("deity", JSON, nullable=True),
    )
    deity_markdown: str | None = Field(
        default=None,
        sa_column=Column("deity_markdown", String, nullable=True),
    )
    domain: list[Any] = Field(
        default=None,
        sa_column=Column("domain", JSON, nullable=True),
    )
    domain_markdown: str = Field(
        default=None,
        sa_column=Column("domain_markdown", String, nullable=True),
    )
    duration: int | None = Field(
        default=None,
        sa_column=Column("duration", Integer, nullable=True),
    )
    duration_raw: str | None = Field(
        default=None,
        sa_column=Column("duration_raw", String, nullable=True),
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
    heighten: list[Any] | None = Field(
        default=None,
        sa_column=Column("heighten", JSON, nullable=True),
    )
    heighten_group: list[Any] = Field(
        default=None,
        sa_column=Column("heighten_group", JSON, nullable=True),
    )
    heighten_level: list[Any] = Field(
        default=None,
        sa_column=Column("heighten_level", JSON, nullable=True),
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
    level: int = Field(
        default=None,
        sa_column=Column("level", Integer, nullable=True),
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
    range: int | None = Field(
        default=None,
        sa_column=Column("range", Integer, nullable=True),
    )
    range_raw: str | None = Field(
        default=None,
        sa_column=Column("range_raw", String, nullable=True),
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
    requirement: str | None = Field(
        default=None,
        sa_column=Column("requirement", String, nullable=True),
    )
    requirement_markdown: str | None = Field(
        default=None,
        sa_column=Column("requirement_markdown", String, nullable=True),
    )
    resistance: dict[str, Any] = Field(
        default=None,
        sa_column=Column("resistance", JSON, nullable=True),
    )
    sanctification: list[Any] = Field(
        default=None,
        sa_column=Column("sanctification", JSON, nullable=True),
    )
    saving_throw: str | None = Field(
        default=None,
        sa_column=Column("saving_throw", String, nullable=True),
    )
    saving_throw_markdown: str | None = Field(
        default=None,
        sa_column=Column("saving_throw_markdown", String, nullable=True),
    )
    school: str | None = Field(
        default=None,
        sa_column=Column("school", String, nullable=True),
    )
    search_markdown: str = Field(
        default=None,
        sa_column=Column("search_markdown", String, nullable=True),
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
    spell_type: str = Field(
        default=None,
        sa_column=Column("spell_type", String, nullable=True),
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
    target: str | None = Field(
        default=None,
        sa_column=Column("target", String, nullable=True),
    )
    target_markdown: str | None = Field(
        default=None,
        sa_column=Column("target_markdown", String, nullable=True),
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
    trigger: str | None = Field(
        default=None,
        sa_column=Column("trigger", String, nullable=True),
    )
    trigger_markdown: str | None = Field(
        default=None,
        sa_column=Column("trigger_markdown", String, nullable=True),
    )
    weakness: dict[str, Any] = Field(
        default=None,
        sa_column=Column("weakness", JSON, nullable=True),
    )
