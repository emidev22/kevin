# 🗺️ Kevin Project Roadmap

A phased delivery plan for the Spacemarch MMOTTRPG Discord Operations Bot.

---

## Phase 0: Foundations & Infrastructure ✅ [COMPLETE]
- [x] Python 3.14 + `uv` package manager setup
- [x] Docker & Docker Compose setup for local PostgreSQL 16
- [x] Async SQLModel engine & session dependency injection
- [x] Async Alembic migration pipeline configured
- [x] Discord bot gateway connection & instant dev guild slash command sync
- [x] Baseline `/hello` diagnostic command operational
- [x] Ruff linting, formatting, and strict type checking rules configured

---

## Phase 1: In-Database Characters & Ledger Engine 🚧 [CURRENT]
- [ ] Data Models:
  - [ ] Implement `src/models/actor.py` (Character linked to Player, optional `foundry_actor_id`, `actor_type`).
  - [ ] Implement `src/models/transaction.py` (`CreditTransaction` append-only ledger).
  - [ ] Run Alembic migrations for new models.
- [ ] Player & Character Management:
  - [ ] Slash command: `/player register` (Initializes Player record).
  - [ ] Slash command / Modal: `/character create` (Creates in-database PC).
  - [ ] Slash command: `/character list` and `/character view` (Displays character sheet embed).
- [ ] Player Ledger Subsystem (`#player-ledgers`):
  - [ ] Service to provision player's dedicated forum thread.
  - [ ] Pinned living dossier card embed with current credits and character stats.
  - [ ] Slash command: `/ledger balance` and `/ledger history`.
  - [ ] Transaction service with atomic scalar balance updates + receipt dispatch to thread.
  - [ ] Receipt UI: `[ Add Note ]` modal for player annotations.

---

## Phase 2: Mission Operations & Table Organization 🎯
- [ ] Mission Lifecycle Models:
  - [ ] Implement `src/models/mission.py` (`Mission`, `MissionRoster`, `MissionStatus`).
- [ ] Mission Operations:
  - [ ] GM Slash command: `/mission pitch` (Formats pitch card to mission board).
  - [ ] Interactive roster management (Join, Leave, Standby queue).
  - [ ] Table locking & dedicated coordination thread creation.
- [ ] Scheduling & Alerts:
  - [ ] Overlapping availability confirmation embed.
  - [ ] Localized Discord timestamps (`<t:...:F>`, `<t:...:R>`).
  - [ ] 1-click Google Calendar URL generation.
  - [ ] Automated thread reminder pings (24h and 1h prior).

---

## Phase 3: Wiki Integration (BookStack) 📖
- [ ] BookStack Client:
  - [ ] Build `src/controllers/bookstack_controller.py` with `httpx`.
- [ ] After-Action Reports (AAR):
  - [ ] Table wrap-up trigger: `/mission complete`.
  - [ ] Structured debrief modal (Outcome, key discoveries, consequences).
  - [ ] Automated Markdown/HTML generation via Jinja2 template.
  - [ ] Publish page to BookStack via REST API and return wiki link to Discord.
  - [ ] Dispatch high-level summary to `#flotilla-news-wire`.

---

## Phase 4: Foundry VTT Integration 🎲
- [ ] Foundry REST Client:
  - [ ] Build `src/controllers/foundry_controller.py`.
  - [ ] Scan and parse character snapshot data from Foundry actor JSON.
- [ ] VTT Sync:
  - [ ] Command: `/character link-foundry` (Binds existing in-db character to Foundry actor).
  - [ ] Command: `/character sync` (Pulls latest level, HP, and skill proficiencies into `system_data`).
  - [ ] Dynamic Party Sheet creation in Foundry for locked mission rosters.

---

## Phase 5: Economy Audits, Rules & Polish 🔮
- [ ] Loot & Economy:
  - [ ] Paizo SF2e "Treasure by Level" encounter budget tables.
  - [ ] Knaster's fair-division loot dividend calculation & settlement.
  - [ ] Escrow salary release upon AAR submission.
- [ ] SF2e Rules & Roll Engine:
  - [ ] Modifier stacking rules (`Attribute + Proficiency + Circumstance/Item/Status/Untyped`).
  - [ ] Fortune/Misfortune cancellation & secret roll routing.
  - [ ] Interactive `/roll` UI with post-roll modifier adjustment buttons.
- [ ] Sector Map & Heat Engine:
  - [ ] 7 orbital nodes topology and monthly flotilla migration voting.