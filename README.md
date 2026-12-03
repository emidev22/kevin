# Kevin

[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://python.org)
[![Package Manager](https://img.shields.io/badge/uv-Astral-DE5DE8?logo=astral)](https://github.com/astral-sh/uv)
[![Framework](https://img.shields.io/badge/discord.py-2.4-5865F2?logo=discord&logoColor=white)](https://discordpy.readthedocs.io/)
[![Database](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)](https://postgresql.org)
[![ORM](https://img.shields.io/badge/SQLModel-0.0.50-009688)](https://sqlmodel.tiangolo.com)
[![Linter](https://img.shields.io/badge/Ruff-Linter%20%26%20Formatter-orange)](https://docs.astral.sh/ruff/)

**Kevin** is a Discord-native operations bot built to manage **Spacemarch**, a high-concurrency *Starfinder 2e (SF2e)* MMOTTRPG campaign spanning ~30 structured monthly cycles for ~50 players and ~10 GMs.

Kevin is the campaign orchestration service in the [TIC project hub](https://github.com/emidev22/toremical).

## Status

Kevin currently provides player and character onboarding, cohort and character lookup, retryable Foundry provisioning, and public character ledgers for credits, downtime, and UPBs. The AoN reference compendium has a CLI and async search. The Foundry-backed Shop Catalog can import and look up equipment, descriptions, and images. Cycle and mission workflows, Cyclotron scheduling, Foundry stat imports and inventory operations, Discord compendium lookup, and Infosphere integration are planned work.

- [Roadmap and domain requirements](ROADMAP.md)
- [Repository handoff and verification status](AGENTS.md)
- [Implemented database models](docs/MODEL.md)
- [AoN reference compendium](docs/compendium.md)
- [Foundry-backed Shop Catalog](docs/foundry.md#shop-catalog)

## Architecture

Kevin currently uses Python 3.14, discord.py, async SQLModel, PostgreSQL, Alembic, uv, and Ruff. The TIC design specifies Nextcord as the target Discord library. Discord cogs in `src/views/discord` call application workflows in `src/application`. Campaign models live in `src/models`, with persistence-oriented helpers in `src/services`.

Kevin owns campaign membership, organization, resources, and history. Foundry owns character sheets and inventory. Cyclotron owns availability, and Infosphere owns campaign documentation. The embedded Compendium uses Wayfinder snapshots and a dedicated PostgreSQL schema.

## Local development

### Prerequisites

* [uv](https://docs.astral.sh/uv/) installed
* Docker & Docker Compose running

### 1. Clone & Install

```bash
git clone https://github.com/emidev22/kevin.git
cd kevin
uv sync
```

### 2. Configure Environment

```bash
cp .env.example .env
# Set your development guild ID, Discord token, and database connection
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
* `/register player` privately submits your application for GM review.
* GMs use `/register pending`, `/register approve`, `/register reject`, and `/register retry`.
* `/register character` submits a separate application once the player has no active character.
* GMs select `character: True` on `/register approve`, `/register reject`, or `/register retry` for character applications.
* `/register retire` closes the current character, with `deceased: True` to record a death.
* Player approval provisions the Foundry account and folder. Character approval creates the Kevin character and provisions its actor in that folder when available.

* `/info player` shows a registered player's registration date, GM status, active character, and cohort. Defaults to you.
* `/info character` shows a player's active character details. Defaults to you.
* `/info cohort` shows your cohort, or a named cohort with autocomplete suggestions.
* `/status` is a shortcut for your `/info character` details.

For onboarding, configure `DISCORD_GUILD_ID`, `DISCORD_GM_ROLE_IDS`,
`FOUNDRY_MIDDLEWARE_URL`, `FOUNDRY_API_KEY`, and `FOUNDRY_ACCESS_URL`.
The Starforge REST client ships inside Kevin at `src/integrations/foundry/`.
[Starforge](https://github.com/emidev22/starforge) deploys Foundry and the
middleware together and installs the Fluxgate module. Enable Fluxgate in the
Foundry world and apply all Kevin migrations before testing approval. See
[Foundry deployment and compatibility checks](docs/foundry.md). Foundry setup can be
retried after approval. The consent questionnaire is not required for this flow.

## Deployment

Use [docker-compose.yml](docker-compose.yml) and [.env.example](.env.example). The Compose file publishes PostgreSQL for local development. Keep database access private when deploying.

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

## Verification

```bash
# Run Ruff linting and import formatting
uv run ruff check --fix
uv run ruff format

# Run all tests
make test
```

### Character ledger forum

Set `DISCORD_LEDGER_FORUM_ID` to the public ledger forum in the campaign
guild. Give Kevin permission to view the forum, create posts, read message
history, send messages in threads, and manage threads. Character approval opens
one post and adds the owner as a thread member, even when Foundry is offline.
A GM can rerun setup with `/register retry character:True`. Forum visibility
controls who can read ledger posts.

### Resource commands

Use `/credits`, `/dt`, and `/upb` with `balance`, `history`, `gain`, or
`spend`. Credits and UPBs also offer `transfer`. GMs can set the optional
`player` target. All changes accept an optional public comment.

Each resource group's `sync` command retries the active character's pending
forum receipts and refreshes the shared opening balance summary. For a
transfer, retry each participant's ledger if both publications failed.
Resource accounting works with Foundry offline.

## License

Kevin's original software is available under the [MIT License](LICENSE).
Third-party content, including the Starfinder reference snapshots in
`data/compendium/`, remains subject to its own terms. See the
[compendium provenance notes](docs/compendium.md#snapshot-provenance).
