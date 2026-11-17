"""Focused tests for the embedded Compendium package."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from click.testing import CliRunner
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateTable
from sqlmodel import SQLModel

from compendium import Compendium
from compendium.cli import cli
from compendium.importer import Importer
from compendium.model_generation import generate_models
from compendium.models import CATEGORY_MODELS, Entry
from compendium.models.auxiliary import EntryCategory, EntryField, EntryFieldValue, EntrySearch
from compendium.models.category import CATEGORY_BASE_FIELDS, CategoryModel
from compendium.models.metadata import CompendiumModel
from compendium.models.registry import TABLE_MODELS
from compendium.postgres_dump import export_postgres_dump
from compendium.seed import seed_snapshots
from compendium.snapshots import SNAPSHOT_FORMAT, SnapshotStore, canonical_json
from compendium.sync import SnapshotSynchronizer
from compendium.wayfinder import WayfinderError


class FakeResult:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []

    def scalars(self) -> FakeResult:
        return self

    def all(self) -> list[Any]:
        return self.values

    def __iter__(self):
        return iter(self.values)


class FakeSession:
    def __init__(
        self,
        *,
        search_results: list[Entry] | None = None,
        records: dict[tuple[type, str], Any] | None = None,
        field_ids: dict[str, int] | None = None,
    ) -> None:
        self.search_results = search_results or []
        self.records = records or {}
        self.field_ids = field_ids or {}
        self.statements: list[Any] = []
        self._execute_count = 0

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    def begin(self) -> FakeSession:
        return self

    async def __aenter_transaction__(self) -> FakeSession:
        return self

    async def get(self, model: type, key: str) -> Any:
        return self.records.get((model, key))

    async def execute(self, statement: Any, *_: Any) -> FakeResult:
        self.statements.append(statement)
        self._execute_count += 1
        if self._execute_count == 1 and self.search_results:
            return FakeResult(self.search_results)
        if "entry_fields" in str(statement) and "SELECT" in str(statement).upper():
            return FakeResult(
                [SimpleNamespace(field_path=field_path, id=field_id) for field_path, field_id in self.field_ids.items()]
            )
        return FakeResult()


class FakeWayfinder:
    def __init__(self, fail_at_offset: int | None = None) -> None:
        self.fail_at_offset = fail_at_offset
        self.failed = False
        self.documents = [
            {"id": f"spells--{index}", "name": f"Spell {index}", "category": "spell", "url": f"/spells/{index}"}
            for index in range(3)
        ]

    def categories(self) -> dict[str, int | None]:
        return {"spell": len(self.documents)}

    def search(self, category: str, limit: int, offset: int) -> list[dict[str, Any]]:
        if offset == self.fail_at_offset and not self.failed:
            self.failed = True
            raise WayfinderError("invalid category")
        return self.documents[offset : offset + limit]


def _entry(entry_id: str, name: str = "Fireball") -> Entry:
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    return Entry(
        id=entry_id,
        name=name,
        category="spell",
        table_name="spells",
        raw_data={"id": entry_id, "name": name, "category": "spell"},
        content_hash="hash",
        created_at=now,
        updated_at=now,
        last_synced_at=now,
    )


def _snapshot(root: Path, categories: dict[str, list[dict[str, Any]]]) -> None:
    manifest_categories: dict[str, dict[str, Any]] = {}
    documents: dict[str, dict[str, Any]] = {}
    for category, records in categories.items():
        path = root / f"{category}.jsonl"
        content = "".join(f"{canonical_json(record)}\n" for record in records).encode()
        path.write_bytes(content)
        manifest_categories[category] = {
            "file": path.name,
            "entries": len(records),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        documents.update({record["id"]: record for record in records})
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "format": SNAPSHOT_FORMAT,
                "entry_count": len(documents),
                "category_count": len(categories),
                "categories": manifest_categories,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_search_loads_common_and_category_specific_fields() -> None:
    entry = _entry("spells--1-fireball")
    spell = CATEGORY_MODELS["spell"](
        id=entry.id,
        name=entry.name,
        category="spell",
        summary="A ball of fire.",
        level=3,
        tradition=["arcane"],
    )
    session = FakeSession(
        search_results=[entry],
        records={(Entry, entry.id): entry, (CATEGORY_MODELS["spell"], entry.id): spell},
    )
    compendium = Compendium(session_factory=lambda: session)

    result = await compendium.search("Fireball")

    assert result is entry
    assert result is not None
    assert result._compendium is compendium
    loaded = await result.load()
    assert isinstance(loaded, CategoryModel)
    assert loaded is not None
    assert loaded.name == "Fireball"
    assert loaded.summary == "A ball of fire."
    assert loaded.level == 3
    assert loaded.tradition == ["arcane"]


@pytest.mark.asyncio
async def test_multi_result_search_attaches_each_entry_and_loads_each_record() -> None:
    entries = [_entry("spells--1-fireball"), _entry("spells--2-fire-shield", "Fire Shield")]
    spells = {(Entry, entry.id): entry for entry in entries} | {
        (CATEGORY_MODELS["spell"], entry.id): CATEGORY_MODELS["spell"](id=entry.id, name=entry.name)
        for entry in entries
    }
    session = FakeSession(search_results=entries, records=spells)
    compendium = Compendium(session_factory=lambda: session)

    results = await compendium.search("fire", limit=20)

    assert isinstance(results, list)
    assert len(results) == 2
    assert all(entry._compendium is compendium for entry in results)
    for entry in results:
        assert await entry.load() is not None


@pytest.mark.asyncio
async def test_unknown_table_missing_record_and_detached_entry_are_handled() -> None:
    entry = _entry("spells--missing-model")
    missing_record = FakeSession(records={(Entry, entry.id): entry})
    compendium = Compendium(session_factory=lambda: missing_record)

    with pytest.raises(ValueError, match="Unknown category table"):
        await compendium.get_from("unknown", "entries; DROP TABLE entries")
    assert await compendium.get_from("unknown", "spells") is None
    assert await compendium.get_from(entry.id, "spells") is None

    detached = _entry("spells--detached")
    with pytest.raises(RuntimeError, match="detached"):
        await detached.load()


def test_category_models_use_isolated_schema_and_shared_fields() -> None:
    assert CompendiumModel.metadata is not SQLModel.metadata
    assert Entry.metadata is CompendiumModel.metadata
    assert all(model.metadata is CompendiumModel.metadata for model in CATEGORY_MODELS.values())
    assert "entries" not in SQLModel.metadata.tables
    assert len(CATEGORY_MODELS) == 64
    assert len(TABLE_MODELS) == 64
    assert all(issubclass(model, CategoryModel) for model in CATEGORY_MODELS.values())
    assert all(model.__table__.schema == "compendium" for model in CATEGORY_MODELS.values())
    assert all(set(model.__table__.columns.keys()) >= CATEGORY_BASE_FIELDS for model in CATEGORY_MODELS.values())
    assert all(
        model.__table__.columns[field].nullable
        for model in CATEGORY_MODELS.values()
        for field in CATEGORY_BASE_FIELDS - {"id"}
    )
    assert all(
        model.model_fields[field].annotation == CategoryModel.model_fields[field].annotation
        for model in CATEGORY_MODELS.values()
        for field in CATEGORY_BASE_FIELDS
    )
    assert all(
        next(iter(model.__table__.c.id.foreign_keys)).target_fullname == "compendium.entries.id"
        for model in CATEGORY_MODELS.values()
    )
    assert {model.__tablename__ for model in (EntryCategory, EntryField, EntryFieldValue, EntrySearch)}.issubset(
        {table.name for table in CompendiumModel.metadata.tables.values()}
    )


def test_postgresql_schema_compiles_without_migration_side_effects() -> None:
    assert len(CompendiumModel.metadata.tables) == 69
    for table in CompendiumModel.metadata.sorted_tables:
        sql = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert f"compendium.{table.name}" in sql
    assert EntrySearch.__table__.c.search_vector.computed is not None


@pytest.mark.asyncio
async def test_external_async_engine_is_wrapped_without_being_owned() -> None:
    engine = create_async_engine("postgresql+asyncpg://user:pass@localhost/test_db")
    try:
        compendium = Compendium(engine=engine)
        session = compendium._session_factory()
        assert session.bind is engine
        await session.close()
    finally:
        await engine.dispose()


def test_snapshot_validation_checks_manifest_and_source_documents(tmp_path: Path) -> None:
    document = {"id": "spells--1", "name": "Fireball", "category": "spell", "url": "/spells/1"}
    _snapshot(tmp_path, {"spell": [document]})

    manifest = SnapshotStore(tmp_path).validate()

    assert manifest["entry_count"] == 1
    assert list(SnapshotStore(tmp_path).iter_category("spell")) == [document]
    (tmp_path / "spell.jsonl").write_text(
        canonical_json({**document, "url": "/spells/changed"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="checksum"):
        SnapshotStore(tmp_path).validate()


def test_committed_wayfinder_snapshots_retain_the_verified_dataset() -> None:
    snapshot_root = Path(__file__).resolve().parents[1] / "data" / "compendium"

    manifest = SnapshotStore(snapshot_root).validate()

    assert manifest["entry_count"] == 11_062
    assert manifest["category_count"] == 64


@pytest.mark.asyncio
async def test_seeding_uses_upserts_and_preserves_category_memberships(tmp_path: Path) -> None:
    document = {
        "id": "spells--1",
        "name": "Fireball",
        "category": "spell",
        "url": "/spells/1",
        "level": 3,
    }
    _snapshot(tmp_path, {"spell": [document], "feat": [document]})
    session = FakeSession(field_ids={"id": 1, "name": 2, "category": 3, "url": 4, "level": 5})

    report = await seed_snapshots(lambda: session, tmp_path, batch_size=10, importer=Importer())

    assert report.entries == 1
    assert report.category_memberships == 2
    assert report.categories == 2
    statements = "\n".join(str(statement.compile(dialect=postgresql.dialect())) for statement in session.statements)
    assert "INSERT INTO compendium.entries" in statements
    assert "ON CONFLICT" in statements
    assert "entry_categories" in statements


def test_postgres_export_uses_pg_dump_for_only_the_compendium_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import compendium.postgres_dump as postgres_dump

    def fake_run(command: list[str], *, stdout: Any, env: dict[str, str], **_: Any) -> SimpleNamespace:
        assert "--schema=compendium" in command
        assert "secret" not in " ".join(command)
        assert env["PGPASSWORD"] == "secret"
        stdout.write(b"-- Compendium schema dump\n")
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(postgres_dump.shutil, "which", lambda _executable: "/usr/bin/pg_dump")
    monkeypatch.setattr(postgres_dump.subprocess, "run", fake_run)
    output = tmp_path / "compendium.sql"

    result = export_postgres_dump("postgresql+asyncpg://user:secret@localhost/kevin", output)

    assert result == output
    assert output.read_text(encoding="utf-8") == "-- Compendium schema dump\n"


def test_model_generation_reads_snapshots_and_does_not_write_by_default(tmp_path: Path) -> None:
    snapshot_root = tmp_path / "snapshots"
    snapshot_root.mkdir()
    _snapshot(
        snapshot_root,
        {"spell": [{"id": "spells--1", "name": "Fireball", "category": "spell", "url": "/spells/1", "level": 3}]},
    )
    output = tmp_path / "models"

    report = generate_models(snapshot_root, output)

    assert report.categories == 1
    assert report.changed_files
    assert not output.exists()


def test_snapshot_sync_resumes_without_replacing_last_complete_category(tmp_path: Path) -> None:
    old_document = {"id": "spells--old", "name": "Old", "category": "spell", "url": "/spells/old"}
    _snapshot(tmp_path, {"spell": [old_document]})
    first_run = SnapshotSynchronizer(
        tmp_path,
        FakeWayfinder(fail_at_offset=2),
        page_size=2,
        min_delay=0,
        max_delay=0,
        sleeper=lambda _delay: None,
    ).run()

    assert first_run.status == "partial"
    assert list(SnapshotStore(tmp_path).iter_category("spell")) == [old_document]
    assert (tmp_path / ".sync-state.json").is_file()

    resumed = SnapshotSynchronizer(
        tmp_path,
        FakeWayfinder(),
        page_size=2,
        min_delay=0,
        max_delay=0,
        sleeper=lambda _delay: None,
    ).run(resume=True)

    assert resumed.status == "completed"
    assert len(list(SnapshotStore(tmp_path).iter_category("spell"))) == 3
    assert not (tmp_path / ".sync-state.json").exists()


def test_package_cli_help_is_descriptive_and_database_commands_need_injection() -> None:
    runner = CliRunner()
    help_result = runner.invoke(cli, ["--help"])
    sync_help = runner.invoke(cli, ["sync", "--help"])

    assert help_result.exit_code == 0
    assert sync_help.exit_code == 0
    assert "canonical per-category JSONL snapshots" in sync_help.output
    assert "generate-models" in help_result.output
    assert "export" in help_result.output

    seed_result = runner.invoke(cli, ["seed"])

    assert seed_result.exit_code != 0
    assert "host-provided async session factory" in seed_result.output
