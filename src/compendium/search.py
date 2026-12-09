"""PostgreSQL full-text and name search over the central entry registry."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlmodel import col

from compendium.models import Entry
from compendium.models.auxiliary import EntryCategory, EntrySearch

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def search_entries(
    session: AsyncSession,
    query: str,
    category: str | None = None,
    limit: int = 50,
    exact_name: bool = False,
    partial_name: bool = False,
) -> list[Entry]:
    """Search entries by full-text relevance or exact/partial name."""
    if limit <= 0:
        raise ValueError("limit must be greater than zero")
    statement = select(Entry)
    if category is not None:
        statement = statement.join(EntryCategory, col(EntryCategory.entry_id) == col(Entry.id)).where(
            col(EntryCategory.category) == category
        )
    if exact_name:
        statement = statement.where(func.lower(col(Entry.name)) == query.lower()).order_by(col(Entry.name))
    elif partial_name:
        statement = statement.where(col(Entry.name).ilike(f"%{query}%")).order_by(col(Entry.name))
    else:
        tsquery = func.websearch_to_tsquery("simple", query)
        statement = (
            statement.join(EntrySearch, col(EntrySearch.entry_id) == col(Entry.id))
            .where(col(EntrySearch.search_vector).bool_op("@@")(tsquery))
            .order_by(func.ts_rank(col(EntrySearch.search_vector), tsquery).desc(), col(Entry.name))
        )
    results = await session.execute(statement.limit(limit))
    return list(results.scalars().all())
