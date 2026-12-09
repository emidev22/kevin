"""Compendium tables supporting category membership, discovered fields, and search."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Column, Computed, Index
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlmodel import Field

from compendium.models.metadata import CompendiumModel


class EntryCategory(CompendiumModel, table=True):
    """Many-to-many category membership for central entries."""

    __tablename__ = "entry_categories"  # pyright: ignore[reportAssignmentType]

    entry_id: str = Field(
        primary_key=True,
        foreign_key="compendium.entries.id",
        ondelete="CASCADE",
    )
    category: str = Field(primary_key=True)


class EntryField(CompendiumModel, table=True):
    """Metadata for a dynamically discovered Wayfinder field."""

    __tablename__ = "entry_fields"  # pyright: ignore[reportAssignmentType]

    id: int | None = Field(default=None, primary_key=True)
    field_path: str = Field(unique=True)
    field_name: str
    value_type: str
    first_seen_at: datetime
    last_seen_at: datetime


class EntryFieldValue(CompendiumModel, table=True):
    """A discovered value for one entry and field."""

    __tablename__ = "entry_field_values"  # pyright: ignore[reportAssignmentType]

    id: int | None = Field(default=None, primary_key=True)
    entry_id: str = Field(foreign_key="compendium.entries.id", ondelete="CASCADE")
    field_id: int = Field(foreign_key="compendium.entry_fields.id", ondelete="CASCADE")
    value: str | None = None
    value_type: str
    array_index: int | None = None

    __table_args__ = (
        Index("entry_field_values_field_idx", "field_id", "value"),
        Index("entry_field_values_entry_idx", "entry_id"),
    )


class EntrySearch(CompendiumModel, table=True):
    """Full-text search document maintained alongside each central entry."""

    __tablename__ = "entry_search"  # pyright: ignore[reportAssignmentType]

    entry_id: str = Field(
        primary_key=True,
        foreign_key="compendium.entries.id",
        ondelete="CASCADE",
    )
    name: str
    summary: str | None = None
    text: str | None = None
    markdown: str | None = None
    search_vector: Any = Field(
        sa_column=Column(
            TSVECTOR,
            Computed(
                "to_tsvector('simple'::regconfig, "
                "coalesce(name, '') || ' ' || coalesce(summary, '') || ' ' || "
                "coalesce(text, '') || ' ' || coalesce(markdown, ''))",
                persisted=True,
            ),
            nullable=False,
        )
    )

    __table_args__ = (Index("entry_search_vector_idx", "search_vector", postgresql_using="gin"),)
