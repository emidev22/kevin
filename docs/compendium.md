# Archives of Nethys reference compendium

The AoN reference compendium is an embedded Python package at `src/compendium`. It is not a
service and does not create or own a database engine. Kevin supplies its
existing async SQLAlchemy engine or session factory.

Use `compendium.Compendium` in Python or `python -m src.compendium_cli inspect
search` for rules lookup and source links. For equipment selection and Foundry
item UUIDs, use the [Shop Catalog](foundry.md#shop-catalog).

## Snapshot provenance

The checked-in snapshots contain third-party Starfinder Second Edition
reference material acquired through Wayfinder. Records retain source URLs and
publication metadata where supplied. Review the source terms and any required
notices before redistributing the snapshots.

## Data and database architecture

Wayfinder is the source connector. Acquired records are stored as checked,
category-organized JSON Lines snapshots in `data/compendium/`, alongside a
manifest containing entry counts and per-file SHA-256 checksums. These snapshots
are the canonical acquired source data; synchronization and model generation
do not require a database.

Kevin's PostgreSQL database stores Compendium objects in the `compendium`
schema:

- `entries` is the central registry for IDs, names, categories, table names,
  source URLs, summaries, raw JSON, content hashes, and timestamps.
- Each Wayfinder category has a generated SQLModel table. Those models inherit
  from `CategoryModel` for the common fields that are consistently present.
  Category-specific fields remain on their respective models; `summary`, for
  example, is not universal.
- `entry_categories` preserves multiple category memberships.
- `entry_fields` and `entry_field_values` retain dynamically discovered data.
- `entry_search` maintains PostgreSQL full-text search data with a GIN index.

Compendium models use isolated `CompendiumModel.metadata`, not Kevin's global
SQLModel metadata. Kevin's existing Alembic environment includes both metadata
objects and restricts autogeneration to `public` and `compendium`. Compendium
does not define a separate migration system; Kevin's Alembic history owns
schema changes.

## Acquisition and model generation

Fetch or refresh the canonical snapshots without opening a database connection:

```sh
uv run compendium sync
uv run compendium sync --category spell
uv run compendium sync --resume
```

Wayfinder settings are controlled by `WAYFINDER_COMMAND`, `WAYFINDER_SYSTEM`,
`WAYFINDER_PAGE_SIZE`, `WAYFINDER_MIN_DELAY`, `WAYFINDER_MAX_DELAY`,
`WAYFINDER_MAX_RETRIES`, and `WAYFINDER_TIMEOUT`. `COMPENDIUM_SNAPSHOT_PATH`
can override the default snapshot directory.

Model generation reads and validates the snapshots. By default it only reports
differences; review them before applying generated changes:

```sh
uv run compendium generate-models
uv run compendium generate-models --write
```

## Async Python API

Pass Kevin's existing async session factory. Compendium does not initialize,
close, or dispose the injected resource.

```python
from compendium import Compendium
from src.database import async_session_maker

compendium = Compendium(session_factory=async_session_maker)
entry = await compendium.search("Fireball")

if entry is not None:
    print(entry.name, entry.source_url)
    spell = await entry.load()
    if spell is not None:
        print(spell.name, spell.summary, spell.level, spell.tradition)

entries = await compendium.search("fire", limit=20)
for entry in entries:
    item = await entry.load()
    if item is not None:
        print(item.name, item.summary)
```

`Entry.load()` resolves table names only through the generated model registry.
Entries returned by search are attached to the originating `Compendium`;
manually loaded or detached entries raise a clear error on `load()`.

## Seeding and inspection

The package CLI handles acquisition, generation, and JSON export directly.
Database commands go through a small Kevin-owned adapter so the package never
imports Kevin configuration:

```sh
uv run python -m src.compendium_cli seed
uv run python -m src.compendium_cli inspect stats
uv run python -m src.compendium_cli inspect categories
uv run python -m src.compendium_cli inspect schema
uv run python -m src.compendium_cli inspect search "fireball"
```

Seeding validates the snapshot manifest before writing and performs
conflict-safe, repeatable upserts. It does not truncate tables or modify the
snapshot files. Apply schema revisions separately with Kevin's normal Alembic
workflow after reviewing the pending revision.

## Export

Export the original Wayfinder documents as a JSON array, or create a standalone
PostgreSQL SQL dump of only the `compendium` schema:

```sh
uv run compendium export json data/sf2e.json
uv run python -m src.compendium_cli export postgres data/compendium-postgres.sql
```

The PostgreSQL command uses the installed `pg_dump`; it does not insert data
into another database. Kevin's existing database URL and credentials are
provided by the host adapter and are not added as Compendium-specific settings.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

PostgreSQL integration tests must use a separate disposable test database.
Never point destructive schema tests at Kevin's development database.
