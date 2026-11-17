"""Generated equipment model from the local Wayfinder data snapshot."""

from typing import Any

from sqlalchemy import JSON, Boolean, Column, Float, Integer, String
from sqlmodel import Field

from compendium.models.category import CategoryModel


class EquipmentModel(CategoryModel, table=True):
    """Typed record for the Wayfinder equipment category."""

    actions: str | None = Field(
        default=None,
        sa_column=Column("actions", String, nullable=True),
    )
    actions_number: int | None = Field(
        default=None,
        sa_column=Column("actions_number", Integer, nullable=True),
    )
    ammunition: str | None = Field(
        default=None,
        sa_column=Column("ammunition", String, nullable=True),
    )
    ammunition_markdown: str | None = Field(
        default=None,
        sa_column=Column("ammunition_markdown", String, nullable=True),
    )
    attribute: list[Any] = Field(
        default=None,
        sa_column=Column("attribute", JSON, nullable=True),
    )
    base_item: list[Any] | None = Field(
        default=None,
        sa_column=Column("base_item", JSON, nullable=True),
    )
    base_item_markdown: str = Field(
        default=None,
        sa_column=Column("base_item_markdown", String, nullable=True),
    )
    bulk: float = Field(
        default=None,
        sa_column=Column("bulk", Float, nullable=True),
    )
    bulk_raw: str | None = Field(
        default=None,
        sa_column=Column("bulk_raw", String, nullable=True),
    )
    deity: list[Any] = Field(
        default=None,
        sa_column=Column("deity", JSON, nullable=True),
    )
    domain: list[Any] = Field(
        default=None,
        sa_column=Column("domain", JSON, nullable=True),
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
    hands: str | None = Field(
        default=None,
        sa_column=Column("hands", String, nullable=True),
    )
    is_standard_ancestry_feat: bool = Field(
        default=None,
        sa_column=Column("is_standard_ancestry_feat", Boolean, nullable=True),
    )
    item_category: str = Field(
        default=None,
        sa_column=Column("item_category", String, nullable=True),
    )
    item_child_id: list[Any] | None = Field(
        default=None,
        sa_column=Column("item_child_id", JSON, nullable=True),
    )
    item_parent_id: str | None = Field(
        default=None,
        sa_column=Column("item_parent_id", String, nullable=True),
    )
    item_subcategory: str | None = Field(
        default=None,
        sa_column=Column("item_subcategory", String, nullable=True),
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
    pfs: str = Field(
        default=None,
        sa_column=Column("pfs", String, nullable=True),
    )
    price: int | None = Field(
        default=None,
        sa_column=Column("price", Integer, nullable=True),
    )
    price_raw: str | None = Field(
        default=None,
        sa_column=Column("price_raw", String, nullable=True),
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
    saving_throw: str | None = Field(
        default=None,
        sa_column=Column("saving_throw", String, nullable=True),
    )
    saving_throw_markdown: str | None = Field(
        default=None,
        sa_column=Column("saving_throw_markdown", String, nullable=True),
    )
    search_markdown: str = Field(
        default=None,
        sa_column=Column("search_markdown", String, nullable=True),
    )
    skill: list[Any] | None = Field(
        default=None,
        sa_column=Column("skill", JSON, nullable=True),
    )
    skill_markdown: str | None = Field(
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
    spoilers: str | None = Field(
        default=None,
        sa_column=Column("spoilers", String, nullable=True),
    )
    stage: list[Any] | None = Field(
        default=None,
        sa_column=Column("stage", JSON, nullable=True),
    )
    stage_markdown: str | None = Field(
        default=None,
        sa_column=Column("stage_markdown", String, nullable=True),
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
    trait_raw: list[Any] | None = Field(
        default=None,
        sa_column=Column("trait_raw", JSON, nullable=True),
    )
    usage: str | None = Field(
        default=None,
        sa_column=Column("usage", String, nullable=True),
    )
    usage_markdown: str | None = Field(
        default=None,
        sa_column=Column("usage_markdown", String, nullable=True),
    )
    weakness: dict[str, Any] = Field(
        default=None,
        sa_column=Column("weakness", JSON, nullable=True),
    )
