"""Async registry search and typed category-record access."""

from __future__ import annotations

from typing import TYPE_CHECKING, overload

from compendium.database import SessionFactory, create_session_factory
from compendium.models import Entry
from compendium.models.registry import TABLE_MODELS
from compendium.search import search_entries

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from compendium.models.category import CategoryModel


class Compendium:
    """Search shared entry metadata and load its registered category model."""

    def __init__(
        self,
        *,
        engine: AsyncEngine | None = None,
        session_factory: SessionFactory | None = None,
    ) -> None:
        """Use a host-managed async engine or session factory without taking ownership."""
        self._session_factory = create_session_factory(
            engine=engine,
            session_factory=session_factory,
        )

    @overload
    async def search(self, query: str, category: str | None = None) -> Entry | None: ...

    @overload
    async def search(self, query: str, category: str | None = None, *, limit: int) -> list[Entry]: ...

    async def search(
        self,
        query: str,
        category: str | None = None,
        *,
        limit: int | None = None,
    ) -> Entry | list[Entry] | None:
        """Return the best match, or a list when an explicit limit is supplied."""
        if not query.strip():
            raise ValueError("query must not be empty")
        result_limit = 1 if limit is None else limit
        if result_limit <= 0:
            raise ValueError("limit must be greater than zero")
        async with self._session_factory() as session:
            entries = await search_entries(session, query, category=category, limit=result_limit)
        for entry in entries:
            self._attach(entry)
        if limit is None:
            return entries[0] if entries else None
        return entries

    async def search_by_id(self, entry_id: str) -> Entry | None:
        """Return a registry entry by its stable Wayfinder identifier."""
        async with self._session_factory() as session:
            entry = await session.get(Entry, entry_id)
        if entry is not None:
            self._attach(entry)
        return entry

    async def get_from(self, entry_id: str, table_name: str) -> CategoryModel | None:
        """Load a category record after validating its table against the static registry."""
        model = TABLE_MODELS.get(table_name)
        if model is None:
            raise ValueError(f"Unknown category table: {table_name!r}")
        async with self._session_factory() as session:
            entry = await session.get(Entry, entry_id)
            if entry is None:
                return None
            if entry.table_name != table_name:
                raise ValueError(f"Entry {entry_id!r} belongs to {entry.table_name!r}, not {table_name!r}")
            return await session.get(model, entry_id)

    def _attach(self, entry: Entry) -> None:
        entry._compendium = self
