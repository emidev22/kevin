"""Click commands for snapshot acquisition, PostgreSQL seeding, and inspection."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import click
from sqlalchemy import func, select
from sqlmodel import col

from compendium.config import Config
from compendium.getter import Compendium
from compendium.json_export import export_to_json
from compendium.model_generation import generate_models
from compendium.models import Entry
from compendium.models.auxiliary import EntryCategory, EntryField, EntryFieldValue
from compendium.models.metadata import CompendiumModel
from compendium.postgres_dump import export_postgres_dump
from compendium.seed import seed_snapshots
from compendium.sync import SnapshotSynchronizer
from compendium.wayfinder import WayfinderClient


@click.group(
    context_settings={"help_option_names": ["-h", "--help"], "max_content_width": 100},
    help="Acquire, generate, seed, search, and export the Starfinder 2e Compendium.",
    no_args_is_help=True,
)
@click.version_option(version="0.1.0", prog_name="compendium")
def cli() -> None:
    """Run Compendium commands."""


def _session_factory(context: click.Context) -> Any:
    options = context.find_root().obj
    factory = options.get("session_factory") if isinstance(options, dict) else None
    if factory is None:
        raise click.ClickException(
            "This command requires a host-provided async session factory. "
            "Run it through Kevin's Compendium CLI adapter."
        )
    return factory


def _config() -> Config:
    try:
        return Config.from_env()
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@cli.command(help="Fetch Wayfinder data into canonical per-category JSONL snapshots.")
@click.option("--category", help="Fetch only one Wayfinder category.")
@click.option("--resume", is_flag=True, help="Resume categories interrupted by an earlier sync.")
@click.option("--verbose", is_flag=True, help="Show detailed acquisition logs.")
@click.option("--snapshots", type=click.Path(path_type=Path), help="Use a snapshot directory other than the default.")
def sync(category: str | None, resume: bool, verbose: bool, snapshots: Path | None) -> None:
    """Acquire source data without requiring a database connection."""
    config = _config()
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(message)s")
    client = WayfinderClient(config.wayfinder_command, config.wayfinder_system, config.timeout)
    synchronizer = SnapshotSynchronizer(
        snapshots or config.snapshot_path,
        client,
        config.page_size,
        config.min_delay,
        config.max_delay,
        config.max_retries,
    )
    try:
        report = synchronizer.run(category=category, resume=resume)
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"Synchronization {report.status}: {report.categories_completed}/{report.categories_total} "
        f"categories completed; {report.entries_seen:,} documents fetched in {report.duration_seconds:.1f}s."
    )
    if report.errors:
        raise click.ClickException("\n".join(report.errors))


@cli.command(
    "generate-models",
    help="Compare generated SQLModels with snapshots; no network or database access is used.",
)
@click.option("--snapshots", type=click.Path(path_type=Path), help="Use a snapshot directory other than the default.")
@click.option("--output", type=click.Path(path_type=Path), help="Model package directory to inspect or update.")
@click.option("--write", is_flag=True, help="Write changed generated files; without this flag, only report changes.")
def generate_models_command(snapshots: Path | None, output: Path | None, write: bool) -> None:
    """Generate typed category models from validated source snapshots."""
    config = _config()
    model_dir = output or Path(__file__).resolve().parent / "models"
    try:
        report = generate_models(snapshots or config.snapshot_path, model_dir, write=write)
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    if report.changed_files:
        action = "Updated" if write else "Would update"
        click.echo(f"{action} {len(report.changed_files)} files:")
        for path in report.changed_files:
            click.echo(f"  {path}")
        if not write:
            click.echo("Review the changes, then rerun with --write to apply them.")
    else:
        click.echo(f"All {report.categories} generated category models are current.")
    click.echo(f"JSON-backed/heterogeneous fields: {report.json_fields}")
    click.echo(f"Optional fields: {report.optional_fields}")


@cli.command(help="Idempotently load validated snapshots into Kevin's PostgreSQL Compendium schema.")
@click.option("--snapshots", type=click.Path(path_type=Path), help="Use a snapshot directory other than the default.")
@click.option("--batch-size", type=click.IntRange(min=1), default=200, show_default=True)
@click.pass_context
def seed(context: click.Context, snapshots: Path | None, batch_size: int) -> None:
    """Seed through an externally supplied async SQLAlchemy session factory."""
    config = _config()
    try:
        report = asyncio.run(
            seed_snapshots(
                _session_factory(context),
                snapshots or config.snapshot_path,
                batch_size=batch_size,
            )
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"Seeded {report.entries:,} entries, {report.category_memberships:,} category memberships, "
        f"and {report.categories} categories."
    )


@cli.group(help="Query the PostgreSQL Compendium schema.")
def inspect() -> None:
    """Inspect persisted Compendium data."""


@inspect.command(help="Show total entries, category memberships, and discovered fields.")
@click.pass_context
def stats(context: click.Context) -> None:
    """Print aggregate row counts."""
    factory = _session_factory(context)

    async def get_stats() -> dict[str, int]:
        async with factory() as session:
            return {
                "entries": await session.scalar(select(func.count()).select_from(Entry)) or 0,
                "category_memberships": await session.scalar(select(func.count()).select_from(EntryCategory)) or 0,
                "fields": await session.scalar(select(func.count()).select_from(EntryField)) or 0,
                "field_values": await session.scalar(select(func.count()).select_from(EntryFieldValue)) or 0,
            }

    click.echo(json.dumps(asyncio.run(get_stats()), indent=2))


@inspect.command(help="List category membership counts.")
@click.pass_context
def categories(context: click.Context) -> None:
    """Print the number of entries in each category."""
    factory = _session_factory(context)

    async def get_categories() -> list[tuple[str, int]]:
        async with factory() as session:
            result = await session.execute(
                select(col(EntryCategory.category), func.count())
                .group_by(col(EntryCategory.category))
                .order_by(col(EntryCategory.category))
            )
            return [(category, count) for category, count in result]

    for category, count in asyncio.run(get_categories()):
        click.echo(f"{category}: {count:,}")


@inspect.command(help="Show schema and row counts for all registered Compendium tables.")
@click.pass_context
def schema(context: click.Context) -> None:
    """Print mapped table columns and live row counts."""
    factory = _session_factory(context)

    async def get_schema() -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        async with factory() as session:
            for table in sorted(CompendiumModel.metadata.sorted_tables, key=lambda item: item.name):
                count = await session.scalar(select(func.count()).select_from(table)) or 0
                result.append(
                    {
                        "table": f"{table.schema}.{table.name}",
                        "rows": count,
                        "columns": [
                            {
                                "name": column.name,
                                "type": str(column.type),
                                "nullable": column.nullable,
                                "primary_key": column.primary_key,
                            }
                            for column in table.columns
                        ],
                    }
                )
        return result

    for table in asyncio.run(get_schema()):
        click.echo(f"{table['table']} ({table['rows']:,} rows)")
        for column in table["columns"]:
            nullability = "NULL" if column["nullable"] else "NOT NULL"
            primary_key = " PK" if column["primary_key"] else ""
            click.echo(f"  {column['name']}: {column['type']} {nullability}{primary_key}")


@inspect.command(help="Search persisted entries and their category metadata.")
@click.argument("query")
@click.option("--category", help="Restrict results to a category membership.")
@click.option("--limit", type=click.IntRange(min=1), default=20, show_default=True)
@click.pass_context
def search(context: click.Context, query: str, category: str | None, limit: int) -> None:
    """Search with PostgreSQL full-text ranking."""
    compendium = Compendium(session_factory=_session_factory(context))

    async def run_search() -> list[Entry]:
        entries = await compendium.search(query, category=category, limit=limit)
        assert isinstance(entries, list)
        return entries

    for entry in asyncio.run(run_search()):
        click.echo(f"{entry.id} | {entry.name} | {entry.category} | {entry.source_url or ''}")


@inspect.command(help="Show one entry from the central registry.")
@click.argument("entry_id")
@click.pass_context
def show(context: click.Context, entry_id: str) -> None:
    """Print one central registry record."""
    compendium = Compendium(session_factory=_session_factory(context))
    entry = asyncio.run(compendium.search_by_id(entry_id))
    if entry is None:
        raise click.ClickException(f"No entry found for ID {entry_id!r}")
    click.echo(json.dumps(entry.model_dump(mode="json"), ensure_ascii=False, indent=2))


@cli.group(help="Export source documents or the PostgreSQL Compendium schema.")
def export() -> None:
    """Export Compendium data."""


@export.command("json", help="Write source documents as a UTF-8 JSON array ordered by stable ID.")
@click.argument("output", type=click.Path(path_type=Path), required=False)
@click.option("--snapshots", type=click.Path(path_type=Path), help="Use a snapshot directory other than the default.")
def export_json(output: Path | None, snapshots: Path | None) -> None:
    """Export original Wayfinder source documents."""
    config = _config()
    output_path = output or config.snapshot_path.parent / "sf2e.json"
    try:
        count = export_to_json(snapshots or config.snapshot_path, output_path)
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Exported {count:,} original documents to {output_path}.")


@export.command("postgres", help="Write a standalone pg_dump of the Compendium schema.")
@click.argument("output", type=click.Path(path_type=Path), required=False)
@click.pass_context
def export_postgres(context: click.Context, output: Path | None) -> None:
    """Dump only the Compendium schema without inserting into another database."""
    options = context.find_root().obj
    database_url = options.get("database_url") if isinstance(options, dict) else None
    if not isinstance(database_url, str) or not database_url:
        raise click.ClickException("PostgreSQL export requires the host application's database URL.")
    output_path = output or Path("data/compendium-postgres.sql")
    try:
        path = export_postgres_dump(database_url, output_path)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote PostgreSQL Compendium schema dump to {path}.")
