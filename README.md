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

Kevin currently provides player and character onboarding, cohort and character lookup, an initial cycle lifecycle and participation-interest workflow, retryable Foundry provisioning, and public character ledgers for credits, downtime, and UPBs. Players can queue and track Foundry grants and removals from Discord. The AoN reference compendium supports async search. The Foundry-backed Shop Catalog can import and look up equipment, descriptions, and images. Mission workflows, Cyclotron scheduling, cycle closure summaries and inactivity checks, Foundry stat imports, equipment purchases and sales, Discord compendium lookup, and Infosphere integration are planned work.

- [Roadmap and domain requirements](ROADMAP.md)
- [Repository handoff and verification status](AGENTS.md)
- [Implemented database models](docs/MODEL.md)
- [AoN reference compendium](docs/compendium.md)
- [Foundry-backed Shop Catalog](docs/foundry.md#shop-catalog)

## Architecture

Kevin uses Python 3.14, discord.py, async SQLModel, PostgreSQL, Alembic, uv, and Ruff. Discord cogs in `src/views/discord` call application workflows in `src/application`. Campaign models live in `src/models`, with persistence-oriented helpers in `src/services`.

Shared GM authorization and per-member transaction locks live in `src/application/campaign_access.py`; Discord role extraction lives in `src/views/discord/permissions.py`. Registration, ledger, inventory, and cycle database queries belong to their application modules. Command responses are public by default; the cycle interest button's confirmation is ephemeral by owner decision.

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
* `/cycle open` opens a cycle with inclusive dates, a directive and rules. Enter `dd-mm` for the next occurrence or `dd-mm-yyyy` for an explicit date, including a past date. `/cycle extend` accepts the same date input; `/cycle close` closes the cycle. Players can toggle interest on the announcement, which shows counts by cohort; their confirmations are private. `/cycle status` also shows the counts. Configure `DISCORD_CYCLE_CHANNEL_ID` and `DISCORD_CYCLE_NOTIFY_ROLE_ID`, and use `/cycle publish` if posting failed.
  Set `CYCLE_TIMEZONE` to the campaign's IANA time zone (default `UTC`); cycle dates start at 00:00 and end at 23:59 in that zone, and Discord displays absolute and relative timestamps. Single-digit days and months are accepted. Yearless dates resolve to the next occurrence, including today; a four-digit year specifies the exact date. If Discord posting fails, the cycle remains open and `/cycle publish` retries it.
* `/register player` submits your application for GM review. Users with a configured GM role are approved automatically.
* GMs use `/register pending`, `/register approve`, `/register reject`, and `/register retry`.
* `/register character name:<name>` automatically registers your active character and creates a blank named actor in your personal Foundry folder. Rerun it to resume setup if Foundry was unavailable.
* Edit the actor in Foundry and discuss statblock review directly with your GM.
* `/register retire member:<player>` closes the selected player's current character, with `deceased: True` to record a death. Both move the existing actor to a `Retired` subfolder in the player's Foundry folder. The GUC retries a queued move if Foundry is unavailable.
* GMs use `/register revive member:<player> character:<character>` for either a retired or a deceased character. Choose the player first to see their eligible characters. Revival requires an empty active character slot and keeps the existing actor and ledger.
* Player approval provisions the Foundry account and folder. Character registration links the Foundry actor and sets up the ledger. GMs can use `/register retry member:<player> character:True` to repair setup for active characters.

* `/info player` shows a registered player's registration date, GM status, active character, and cohort. Defaults to you.
* `/info character` shows a player's active character details. Defaults to you.
* `/info cohort` shows your cohort, or a named cohort with autocomplete suggestions.
* `/status` is a shortcut for your `/info character` details.
* Use `/inventory grant` and start typing an item name to choose a Shop Catalog entry. Use `/inventory remove` to choose by name from the target character's live Foundry inventory. Both commands default to your active character and accept an optional `comment` shown in Foundry operation history. Anyone in the campaign server can select another player. These commands leave character balances alone.
* `/inventory deliveries` shows recent requests. Kevin retries Starforge handoff and refreshes delivery status. Fluxgate applies the queue automatically when the owner or a GM logs in, reconnects, or receives a new queued operation in an already-open Foundry browser. The Inventory tab has an Execute fallback and History.
* Each grant or removal posts a queued receipt in the target character's Discord ledger. Kevin edits the same receipt after Starforge reports that the operation applied or failed.

The **Global Update Clock (GUC)** checks saved pending work every 90 seconds
and pauses when the queue is empty. It retries unfinished player provisioning,
character folder moves, tracked inventory delivery, and missing Discord ledger receipts. It resumes
when Kevin saves new work or finds outstanding work on startup. GMs can still
retry Foundry setup immediately.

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
history, send messages in threads, and manage threads. Character registration opens
one post and adds the owner as a thread member. An active character's ledger works while Foundry is offline.
A GM can rerun setup with `/register retry member:<player> character:True`. Forum visibility
controls who can read ledger posts.

### Resource commands

Use `/credits`, `/dt`, and `/upb` with `balance`, `history`, `gain`, or
`spend`. Credits and UPBs also offer `transfer`. GMs can set the optional
`player` target. All changes accept an optional public comment.

Each resource group's `sync` command retries the active character's pending
forum receipts across all three resources and refreshes the shared opening balance summary. For a
transfer, retry each participant's ledger if both publications failed.
Resource accounting works with Foundry offline.

## License

Kevin's original software is available under the [MIT License](LICENSE).
Third-party content, including the Starfinder reference snapshots in
`data/compendium/`, remains subject to its own terms. See the
[compendium provenance notes](docs/compendium.md#snapshot-provenance).
