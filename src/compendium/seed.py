"""Seed Compendium's PostgreSQL schema from validated JSONL snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from compendium.importer import Importer
from compendium.snapshots import SnapshotStore

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class SeedReport:
    """Counts for a completed or partially repeated seed operation."""

    categories: int
    entries: int
    category_memberships: int


async def seed_snapshots(
    session_factory: Callable[[], AsyncSession],
    snapshot_path: Path | str,
    *,
    batch_size: int = 200,
    importer: Importer | None = None,
) -> SeedReport:
    """Idempotently load canonical category snapshots using a caller-owned session factory."""
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    store = SnapshotStore(snapshot_path)
    manifest = store.validate()
    document_ids: set[str] = set()
    memberships = 0
    importer = importer or Importer()

    async with session_factory() as session:
        for category in sorted(manifest["categories"]):
            batch: list[tuple[dict[str, Any], str]] = []
            for document in store.iter_category(category):
                entry_id = document["id"]
                document_ids.add(entry_id)
                memberships += 1
                batch.append((document, category))
                if len(batch) == batch_size:
                    async with session.begin():
                        await importer.import_batch(session, batch)
                    batch.clear()
            if batch:
                async with session.begin():
                    await importer.import_batch(session, batch)

    return SeedReport(
        categories=manifest["category_count"],
        entries=len(document_ids),
        category_memberships=memberships,
    )
