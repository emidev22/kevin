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

Kevin provides onboarding, cohort and character lookup, cycle announcements, participation interest, mission publication and signups, Foundry provisioning, and public resource ledgers. Character commands support importing Foundry statistics, rolling checks, earning income, retraining, crafting, buying equipment, and tracking Foundry inventory deliveries. The Shop Catalog caches Foundry equipment and the AoN reference compendium supports async rules search. Mission attendance, Cyclotron scheduling, cycle closure summaries and inactivity checks, equipment trades, Discord compendium lookup, and Infosphere integration are planned work.

- [Roadmap and domain requirements](ROADMAP.md)
- [Repository handoff and verification status](AGENTS.md)
- [Implemented database models](docs/MODEL.md)
- [AoN reference compendium](docs/compendium.md)
- [Foundry-backed Shop Catalog](docs/foundry.md#shop-catalog)

## Architecture

Kevin uses Python 3.14, discord.py, async SQLModel, PostgreSQL, Alembic, uv, and Ruff. Discord cogs in `src/views/discord` call application workflows in `src/application`. Campaign models live in `src/models`, with persistence-oriented helpers in `src/services`.

Slash commands use `@permission(...)` above `@campaign_guild()`. Discord checks the configured server first. Use `any` for server members, `player` for registered players, `gm` for configured GM roles, and `admin` for Discord administrators. GM and administrator permissions are independent.

The shared `can_act_for()` check allows self-service and GM targeting for protected actions. The Discord helper `require_player_access()` uses the caller's current roles. Inventory grants and removals allow any campaign member to target another player. Buttons and autocomplete check access in their own callbacks.

Shared authorization and per-member transaction locks live in `src/application/campaign_access.py`. Discord checks live in `src/views/discord/permissions.py`. Registration, ledger, inventory, and cycle database queries belong to their application modules. Command responses are public by default; the cycle interest button's confirmation is ephemeral by owner decision.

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
* GMs can use `/mission publish` with a title, hook, cohort, and capacity of 1–25. The optional `gm` defaults to the publisher. Kevin posts in the cycle channel and opens a discussion thread. Give Kevin permission to create public threads there.
* Players use **Join**, **Leave**, or **Switch** on the destination announcement. Joining requires an active character in the eligible cohort. A player can hold one slot per cycle, independently of GM assignments. Closing the cycle ends signups.
* Kevin posts the mission ID inside the discussion thread. Use `/mission refresh` there to retry an update or add the ID to an older thread. The assigned GM can use `/mission cancel` to release the roster. Both commands require the ID outside the thread. Signup feedback and mission and cycle command replies in the announcement channel are private.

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
* `/character import` accepts the statistics JSON exported from your active character’s linked Foundry actor using Fluxgate. A successful import replaces the saved snapshot. Export and import again after changing your sheet.
* `/character skills` shows imported skill and Lore proficiencies, totals, and modifier details. Use the buttons to navigate longer lists.
* `/roll check` suggests imported skills, Lore, saves and Perception. Enter an optional net situational adjustment or a DC to see the degree of success. `/roll d20` works without an imported character and accepts an optional modifier and DC.
* Use `/sell item:<item> amount:<copies>` to preview a sale from your active character's live Foundry inventory. Confirm to queue removal. Kevin pays half the total catalog price, rounded down to whole credits, after Foundry confirms removal. The sale requires a positive payout and an identifiable catalog listing. Use `/inventory deliveries` and `/credits history` to check the result.
* Use `/inventory check` to select an item from your active inventory and see its description, quantity, type, level, rarity and Foundry price. Long descriptions come as text attachments.
* Use `/inventory view` to browse the active character's current Foundry items. The live list shows quantity and available item details, with buttons when it needs multiple pages. A GM can pass `player` to view another character. Use `/inventory grant` and start typing an item name to choose a Shop Catalog entry. Use `/inventory remove` to choose by name from the target character's live Foundry inventory. Both commands default to your active character and accept an optional `comment` shown in Foundry operation history. Anyone in the campaign server can select another player. These commands leave character balances alone.
* `/inventory deliveries` shows recent requests. Kevin retries Starforge handoff and refreshes delivery status. Fluxgate applies the queue automatically when the owner or a GM logs in, reconnects, or receives a new queued operation in an already-open Foundry browser. The Inventory tab has an Execute fallback and History.
* Each grant or removal posts a queued receipt in the target character's Discord ledger. Kevin edits the same receipt after Starforge reports that the operation applied or failed.
* `/buy item:<item>` previews an equipment purchase for your active character. Choose an item at or below your character’s level and optionally specify an `amount` and comment. Each copy costs the catalog price in credits. An uncommon or rare item costs 1 DT per purchase regardless of amount. Confirmation queues Foundry delivery, and a confirmed delivery failure refunds the purchase.

Kevin attempts to hand purchased and successfully crafted items to Starforge immediately after confirmation. Foundry applies queued operations in an eligible browser session. The Global Update Clock retries handoff and refreshes delivery status; the Discord receipt can take up to a background cycle to show the result.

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
# Check lint and formatting
uv run ruff check .
uv run ruff format --check .

# Check Python types, including warnings
make typecheck

# Run all tests
make test
```

`uv sync` installs the pinned BasedPyright development dependency. Its configuration
in `pyproject.toml` checks `src` with Python 3.14 and standard diagnostics. The
current source baseline is zero errors and warnings. Tests and Alembic migrations
are outside this type-checking scope. Run `make typecheck` after code changes and
resolve new findings before committing. The check fails on warnings as well as errors.

SQLModel exposes ordinary Python types on instances and SQLAlchemy expressions
on mapped classes. Use `sqlmodel.col()` when a query needs a column expression
such as `.desc()`, `.is_()`, or a typed join. Existing `Mapped` annotations cover
relationships. A few specific Pyright ignores handle SQLModel table metadata and
Discord autocomplete signatures. Keep any new exceptions limited to the affected
line and diagnostic. Import-cycle diagnostics are disabled for the existing model
and integration imports. The editor's BasedPyright extension uses the same project
configuration and the Python interpreter in `.venv`.

### Character ledger forum

Set `DISCORD_LEDGER_FORUM_ID` to the public ledger forum in the campaign
guild. Give Kevin permission to view the forum, create posts, read message
history, send messages in threads, and manage threads. Character registration opens
one post titled with the character's name and adds the owner as a thread member. The Global Update Clock also
creates missing posts for existing characters and retries interrupted setup.
`/status` and `/info character` link to the ledger. Forum visibility controls
who can read ledger posts. The ledger works while Foundry is offline.

The opening message shows credits, DT, and UPBs. Each transaction adds a reply
with its signed amount, author, timestamp, and any comment. Direct resource
commands attempt publication immediately. Other transactions and failed sends
are picked up by the Global Update Clock.

| Try in the development guild | Expected result |
| --- | --- |
| Register a character and open the ledger link | One forum post appears, the owner is added, and all three balances are zero. |
| Run `/credits gain amount:25 comment:Ledger check`, then `/credits spend amount:5` | The same thread gets a +25 and a −5 receipt. The opening credit balance becomes 20. |
| Run `/sync` twice | The balance remains 20 and neither receipt is duplicated. |
| Transfer credits between active characters | The sender and recipient each get a receipt in their own character's thread, and both balances update. |
| Re-enable posting after a Discord permission failure in the development forum | The saved transaction is published on a subsequent update cycle. The balance changes only once. |

### Resource commands

Use `/credits`, `/dt`, and `/upb` with `balance`, `history`, `gain`, or
`spend`. Credits and UPBs also offer `transfer`. GMs can set the optional
`player` target. Gain, spend, and transfer commands accept an optional public comment.

If a sale or refund would exceed the balance limit, Kevin records the pending amount in the ledger and shows it under `balance`. Spend enough of that resource to make room for the payment. Kevin applies it automatically on a background update.

The shared `/sync` command retries the active character's pending
forum receipts across all three resources and refreshes the shared opening balance summary. For a
transfer, retry each participant's ledger if both publications failed. GMs can use `/sync player:<member>` for another player.
Resource accounting works with Foundry offline.

Use `/dt earn-income` with an imported trained Crafting, Performance or Lore skill and the number of days you want to work. Kevin rolls once for the requested work period and records the DT spent and credits earned in the ledger. A critical failure ends the work after the first day with no pay.

Use `/dt retrain` to propose a change for your active character. A GM can approve using the button or set an alternative cost using **Set cost and approve**. Approval notifies the player with a button to spend the remaining cost. The button records the debit against that request and prevents repeat spending. A generic `/dt spend` only records a ledger debit; it does not advance a retraining request, so use the request's button for now. Request and approval appear as activity in the character ledger, and pending requests appear in its opening message. Apply the change in Foundry and reimport the statistics.

Player applications and retraining requests have GM-only approval buttons. Configure
`DISCORD_APPROVAL_CHANNEL_ID` as a GM text channel or forum where Kevin can create and send
messages in a shared **Approvals** thread or forum post. Notifications link to the original
request and include the same approval button. Retraining buttons approve the
default 7 DT cost. GMs can use **Set cost and approve** to set a different cost.
If notification posting fails, Kevin reports it on the request and the original
button remains available. Failed approval notifications are not currently retried
automatically. Approval buttons continue to work after a bot restart. Approving a
player application queues Foundry provisioning through the Global Update Clock.

Use `/craft item:<item> work_dt:<extra days>` to preview the material and downtime costs for each outcome without spending anything. Set `formula:True` if you have the formula. Press **Confirm craft** to attest to the required feats, tools, workshop and access. Kevin rolls once using your imported Crafting statistics, records the costs and queues the item for Foundry on success. Extra DT stops when it can no longer lower the material cost. A confirmed delivery failure refunds the DT and UPBs spent.

## License

Kevin's original software is available under the [MIT License](LICENSE).
Third-party content, including the Starfinder reference snapshots in
`data/compendium/`, remains subject to its own terms. See the
[compendium provenance notes](docs/compendium.md#snapshot-provenance).
