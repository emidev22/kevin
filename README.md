# 🤖 Kevin — Spacemarch MMOTTRPG Operations Platform

[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://python.org)
[![Package Manager](https://img.shields.io/badge/uv-Astral-DE5DE8?logo=astral)](https://github.com/astral-sh/uv)
[![Framework](https://img.shields.io/badge/discord.py-2.4-5865F2?logo=discord&logoColor=white)](https://discordpy.readthedocs.io/)
[![Database](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)](https://postgresql.org)
[![ORM](https://img.shields.io/badge/SQLModel-0.0.50-009688)](https://sqlmodel.tiangolo.com)
[![Linter](https://img.shields.io/badge/Ruff-Linter%20%26%20Formatter-orange)](https://docs.astral.sh/ruff/)

**Kevin** is a Discord-native operations bot built to manage **Spacemarch**, a high-concurrency *Starfinder 2e (SF2e)* MMOTTRPG campaign spanning ~30 structured monthly turns for ~50 players and ~10 GMs.

Kevin automates table matchmaking, character synchronization with Foundry VTT, append-only economic ledgers, Paizo treasure-by-level audits, and SF2e rules-accurate dice rolling.

### Starfinder 2e Compendium

The Compendium is embedded at `src/compendium`, with Wayfinder JSONL snapshots
as its canonical acquired data and Kevin's PostgreSQL database as its runtime
store. It uses isolated SQLModel metadata and Kevin's existing async database
session factory; it is not a separate service or database.

See [the Compendium guide](./docs/compendium.md) for the async getter API,
snapshot/model workflow, seeding, Alembic integration, and exports.

---

## 🏛️ Architecture: Hexagonal-Inspired

Kevin is organized around a hexagonal (ports-and-adapters) direction, separating campaign models and application workflows from persistence and delivery concerns. These boundaries are still evolving:

* **Models (`src/models/`):** Campaign entities and domain calculations.
* **Application (`src/application/`):** Use cases and startup workflows.
* **Services (`src/services/`):** Persistence-oriented operations.
* **Views (`src/views/`):** Intended Discord and web delivery adapters, under development. Discord commands load as extensions and are organized into theme-specific Cogs; related subcommands share a `GroupCog`.

---

## 🚀 Key Systems

### 1. Foundry VTT Character Ingestion

* **Folder-Assisted Discovery:** Scans player folders (`Spacemarch Players / <Player> / Active`) in Foundry for one-click setup.
* **Immutable Persistence:** Binds characters via permanent `foundry_actor_id` in PostgreSQL so moving tokens into mission folders never breaks campaign state.
* **Dynamic Party Sheets:** Automatically provisions temporary Foundry `party` actors for locked mission rosters.

### 2. Turn Engine & Schedule-Aware Matchmaking

* **Intake Window:** Players submit monthly availability via a mobile-friendly web touch grid authenticated with one-time Discord magic links.
* **Curated Signups:** Ranked choice mission voting (1st, 2nd, 3rd) that automatically hides tables with zero schedule overlap.
* **Bipartite Matcher:** Optimizes table assignments based on preferences, schedule compatibility, and player participation parity.

### 3. Transparent Player Ledgers (`#player-ledgers`)

* DMs are completely deprecated in favor of individual, persistent forum threads per player.
* Features a pinned living dossier embed tracking character stats, credits, and turn status.
* Interactive receipt feed with Discord **`[ Jump to Source ]`** links and **`[ Add / Edit Note ]`** buttons.

### 4. Economy & Knaster's Fair-Division Loot

* **Materialized Balance:** Cached scalar balance on `Player` for $O(1)$ reads paired with an immutable `CreditTransaction` log.
* **Treasure by Level:** GM loot pools are budgeted against Paizo's official SF2e encounter guidelines.
* **Zero-Sum Dividend:** Liquidates unclaimed gear at 50% resale and calculates mathematically fair credit dividends across the table.
* **Escrow Salaries:** Monthly mission salaries are locked until table After-Action Reports (AARs) are submitted.

---

## 🛠️ Tech Stack & Tooling

* **Runtime:** Python 3.14 (PEP 649 deferred annotations enabled)
* **Package Manager:** `uv` (Astral)
* **Linter & Formatter:** `ruff` with strict typing (`TC`, `ASYNC`, `ANN`, `B`)
* **Persistence:** PostgreSQL 16 (Docker Compose) + `SQLModel`
* **Migrations:** `alembic` (Async template via `asyncpg`)
* **Micro-Service:** `fastapi` + `uvicorn` (Availability Grid)

---

## 🏁 Quickstart

### Prerequisites

* [uv](https://docs.astral.sh/uv/) installed
* Docker & Docker Compose running

### 1. Clone & Install

```bash
git clone https://github.com/your-username/kevin.git
cd kevin
uv sync
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your DISCORD_TOKEN and DISCORD_GUILD_ID
```

### 3. Start Database & Run Migrations

```bash
# Start PostgreSQL
docker compose up -d db

# Apply migrations for local development
uv run alembic upgrade head
```

When started with Docker Compose (`make up`), the bot applies migrations before it starts.

### 4. Run the Bot

```bash
uv run python -m src.main
```

Basic Discord commands:

* `/cohorts` lists cohorts, levels, and registered player counts.
* `/register player` takes a player name and registers you to Vanguard. You can optionally select a Discord member to register them instead. The confirmation is public.
* `/register character` registers your character by name, hardcoded class choice, and free-text species.
* `/info player` shows a registered player's registration date, GM status, active character, and cohort. Defaults to you.
* `/info character` shows a player's active character details. Defaults to you.
* `/info cohort` shows your cohort, or a named cohort with autocomplete suggestions.
* `/status` is a shortcut for your `/info character` details.

Docker Compose shortcuts:

```bash
make up    # Start services in the background
make update # Rebuild and recreate the bot container with current code
make logs  # Follow service logs
make down  # Stop and remove services
make test  # Run all tests
```

Alembic shortcuts:

```bash
make migrate MSG="add player fields"  # Generate a revision from model changes
make migrate-run                     # Apply pending revisions
CONFIRM=drop make migrate-clean       # Reset Compose volumes and regenerate/apply a baseline
```

`migrate-clean` is destructive: it removes all Docker Compose volumes (including PostgreSQL data) and replaces the Alembic revision history. Use it only when you intend to reset the local database; do not use it for production or data you need to keep.

---

## 🧪 Testing & Linting

```bash
# Run Ruff linting and import formatting
uv run ruff check --fix
uv run ruff format

# Run all tests
make test
```
