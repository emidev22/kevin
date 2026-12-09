"""Import validated Wayfinder snapshot documents into PostgreSQL."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col

from compendium.models import Entry
from compendium.models.auxiliary import EntryCategory, EntryField, EntryFieldValue, EntrySearch
from compendium.models.registry import CATEGORY_MODELS
from compendium.snapshots import canonical_json

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from compendium.models.category import CategoryModel

EXCLUDED_FIELD_PATHS = frozenset({"text", "markdown", "search_markdown"})
MAX_FIELD_DEPTH = 8


def _scalar_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "null"


def _discover_fields(
    document: dict[str, Any],
    max_depth: int = MAX_FIELD_DEPTH,
    excluded_paths: frozenset[str] = EXCLUDED_FIELD_PATHS,
) -> dict[str, tuple[str, list[tuple[str, str, int | None]]]]:
    """Flatten unknown JSON fields while preserving scalar values and array indexes."""
    discovered: dict[str, tuple[str, list[tuple[str, str, int | None]]]] = {}
    positions: defaultdict[str, int] = defaultdict(int)

    def next_index(path: str) -> int:
        index = positions[path]
        positions[path] += 1
        return index

    def visit(value: Any, path: str, depth: int, inherited_index: int | None = None) -> None:
        if depth > max_depth or path.split(".", 1)[0] in excluded_paths:
            return
        value_type = _json_type(value)
        field_type, values = discovered.setdefault(path, (value_type, []))
        if value_type == "array":
            for item in value:
                if isinstance(item, dict):
                    for key, child in item.items():
                        child_path = f"{path}.{key}"
                        visit(child, child_path, depth + 1, next_index(child_path))
                elif isinstance(item, list):
                    visit(item, path, depth + 1)
                else:
                    values.append((_scalar_text(item), _json_type(item), next_index(path)))
        elif value_type == "object":
            for key, child in value.items():
                visit(child, f"{path}.{key}", depth + 1)
        else:
            values.append((_scalar_text(value), value_type, inherited_index))
        discovered[path] = (field_type, values)

    for key, value in document.items():
        visit(value, key, 1)
    return discovered


def _optional_string(document: dict[str, Any], key: str, entry_id: str) -> str | None:
    value = document.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"Wayfinder entry {entry_id!r} has a non-string {key!r} field")
    return value


class Importer:
    """Idempotently upsert snapshot documents and their discovered values."""

    def __init__(
        self,
        max_field_depth: int = MAX_FIELD_DEPTH,
        excluded_field_paths: frozenset[str] = EXCLUDED_FIELD_PATHS,
    ) -> None:
        if max_field_depth < 1:
            raise ValueError("max_field_depth must be at least one")
        self.max_field_depth = max_field_depth
        self.excluded_field_paths = excluded_field_paths

    async def import_batch(
        self,
        session: AsyncSession,
        records: list[tuple[dict[str, Any], str]],
    ) -> int:
        """Upsert one batch of documents, retaining every category membership."""
        now = datetime.now(UTC)
        documents: dict[str, dict[str, Any]] = {}
        memberships: set[tuple[str, str]] = set()
        for document, membership in records:
            entry_id = document.get("id")
            name = document.get("name")
            category = document.get("category")
            if not isinstance(entry_id, str) or not entry_id:
                raise ValueError("Wayfinder entry is missing a non-empty stable string id")
            if not isinstance(name, str) or not name:
                raise ValueError(f"Wayfinder entry {entry_id!r} is missing a non-empty name")
            if not isinstance(category, str) or category not in CATEGORY_MODELS:
                raise ValueError(f"No generated model exists for Wayfinder category {category!r}")
            if membership not in CATEGORY_MODELS:
                raise ValueError(f"No generated model exists for Wayfinder category {membership!r}")
            if document.get("url") is not None and not isinstance(document["url"], str):
                raise ValueError(f"Wayfinder entry {entry_id!r} has a non-string source URL")
            previous = documents.setdefault(entry_id, document)
            if canonical_json(previous) != canonical_json(document):
                raise ValueError(f"Entry {entry_id!r} has conflicting documents across snapshots")
            memberships.add((entry_id, membership))

        if not documents:
            return 0

        entry_values = []
        search_values = []
        category_values: defaultdict[type[CategoryModel], list[dict[str, Any]]] = defaultdict(list)
        field_values: list[tuple[str, str, str, str, int | None]] = []
        field_definitions: dict[str, str] = {}
        for entry_id, document in documents.items():
            category = document["category"]
            model = CATEGORY_MODELS[category]
            serialized = canonical_json(document)
            content_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
            entry_values.append(
                {
                    "id": entry_id,
                    "name": document["name"],
                    "category": category,
                    "type": _optional_string(document, "type", entry_id),
                    "table_name": model.__tablename__,
                    "source_url": document.get("url"),
                    "summary": _optional_string(document, "summary", entry_id),
                    "text": _optional_string(document, "text", entry_id),
                    "markdown": _optional_string(document, "markdown", entry_id),
                    "raw_data": document,
                    "content_hash": content_hash,
                    "created_at": now,
                    "updated_at": now,
                    "last_synced_at": now,
                }
            )
            search_values.append(
                {
                    "entry_id": entry_id,
                    "name": document["name"],
                    "summary": document.get("summary"),
                    "text": document.get("text"),
                    "markdown": document.get("markdown"),
                }
            )
            table = model.__table__  # pyright: ignore[reportAttributeAccessIssue]
            category_values[model].append(
                {
                    column.name: entry_id if column.name == "id" else document.get(column.name)
                    for column in table.columns
                }
            )
            discovered = _discover_fields(document, self.max_field_depth, self.excluded_field_paths)
            for field_path, (value_type, values) in discovered.items():
                field_definitions[field_path] = value_type
                field_values.extend(
                    (entry_id, field_path, item_value, item_type, array_index)
                    for item_value, item_type, array_index in values
                )

        entry_insert = insert(Entry).values(entry_values)
        await session.execute(
            entry_insert.on_conflict_do_update(
                index_elements=[Entry.id],
                set_={
                    "name": entry_insert.excluded.name,
                    "category": entry_insert.excluded.category,
                    "type": entry_insert.excluded.type,
                    "table_name": entry_insert.excluded.table_name,
                    "source_url": entry_insert.excluded.source_url,
                    "summary": entry_insert.excluded.summary,
                    "text": entry_insert.excluded.text,
                    "markdown": entry_insert.excluded.markdown,
                    "raw_data": entry_insert.excluded.raw_data,
                    "content_hash": entry_insert.excluded.content_hash,
                    "updated_at": now,
                    "last_synced_at": now,
                },
            )
        )
        for model, values in category_values.items():
            category_insert = insert(model).values(values)
            update_columns = {
                column.name: getattr(category_insert.excluded, column.name)
                for column in model.__table__.columns  # pyright: ignore[reportAttributeAccessIssue]
                if column.name != "id"
            }
            await session.execute(category_insert.on_conflict_do_update(index_elements=[model.id], set_=update_columns))

        search_insert = insert(EntrySearch).values(search_values)
        await session.execute(
            search_insert.on_conflict_do_update(
                index_elements=[EntrySearch.entry_id],
                set_={
                    "name": search_insert.excluded.name,
                    "summary": search_insert.excluded.summary,
                    "text": search_insert.excluded.text,
                    "markdown": search_insert.excluded.markdown,
                },
            )
        )
        category_insert = insert(EntryCategory).values(
            [{"entry_id": entry_id, "category": category} for entry_id, category in sorted(memberships)]
        )
        await session.execute(
            category_insert.on_conflict_do_nothing(index_elements=[EntryCategory.entry_id, EntryCategory.category])
        )

        if field_definitions:
            field_rows = [
                {
                    "field_path": field_path,
                    "field_name": field_path.rsplit(".", 1)[-1],
                    "value_type": value_type,
                    "first_seen_at": now,
                    "last_seen_at": now,
                }
                for field_path, value_type in field_definitions.items()
            ]
            field_insert = insert(EntryField).values(field_rows)
            await session.execute(
                field_insert.on_conflict_do_update(
                    index_elements=[EntryField.field_path],
                    set_={
                        "value_type": field_insert.excluded.value_type,
                        "last_seen_at": now,
                    },
                )
            )
            field_rows_result = await session.execute(
                select(col(EntryField.id), col(EntryField.field_path)).where(
                    col(EntryField.field_path).in_(tuple(field_definitions))
                )
            )
            field_ids: dict[str, int] = {}
            for row in field_rows_result:
                if row.id is None:
                    raise RuntimeError(f"Database returned no ID for discovered field {row.field_path!r}")
                field_ids[row.field_path] = row.id
            entry_ids = tuple(documents)
            await session.execute(delete(EntryFieldValue).where(col(EntryFieldValue.entry_id).in_(entry_ids)))
            values_to_insert = []
            for entry_id, field_path, value, value_type, array_index in field_values:
                field_id = field_ids.get(field_path)
                if field_id is None:
                    raise RuntimeError(f"Database returned no ID for discovered field {field_path!r}")
                values_to_insert.append(
                    {
                        "entry_id": entry_id,
                        "field_id": field_id,
                        "value": value,
                        "value_type": value_type,
                        "array_index": array_index,
                    }
                )
            if values_to_insert:
                await session.execute(insert(EntryFieldValue), values_to_insert)

        return len(documents)
