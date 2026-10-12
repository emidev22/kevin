# 🗺️ Kevin Project Roadmap

A phased delivery plan for the Spacemarch MMOTTRPG Discord Operations Bot.

---

## Phase 0: Foundations & Infrastructure ✅

- [x] Python 3.14 + `uv` package manager setup
- [x] Docker & Docker Compose setup for local PostgreSQL 16
- [x] Async SQLModel engine & session dependency injection
- [x] Async Alembic migration pipeline configured
- [x] Discord bot gateway connection & instant dev guild slash command sync
- [x] Baseline `/hello` and `/ping` diagnostic command operational
- [x] Ruff linting, formatting, and strict type checking rules configured

---

## Phase 1: Core Character & Player Ledger Engine 🚧

- [ ] Player & Actor Models
  - [ ] Implement `src/models/actor.py` (supporting Primary PC, Eidolons, Companions, and Drones).
  - [ ] Build character snapshot `JSONB` caching for SF2e skills and proficiencies.
- [ ] Foundry REST Client
  - [ ] Build `src/controllers/foundry_controller.py` with `httpx`.
  - [ ] Implement folder-discovery query (`Spacemarch Players/<Player>/Active`).
  - [ ] Implement `/character register` and `/character sync` slash commands.
- [ ] Player Ledger Subsystem
  - [ ] Implement `src/models/transaction.py` (`CreditTransaction`).
  - [ ] Implement `src/controllers/ledger_controller.py` with atomic balance updates.
  - [ ] Implement Forum creation helper to spawn `#player-ledgers` threads.
  - [ ] Build the pinned living dossier embed and receipt dispatch mechanism.
  - [ ] Add `[ Jump to Source ]` button and `[ Add Note ]` modal to receipts.

---

## Phase 2: SF2e Rules & Dice Engine 🎲

- [ ] Modifier Stacking Logic
  - [ ] Implement pure calculation function for PF2e/SF2e formula:
    $$\text{Check} = d20 + \text{Attribute} + \text{Proficiency} + \max(\text{Typed Bonuses}) - \min(\text{Typed Penalties})$$
  - [ ] Fortune & Misfortune 1-to-1 cancellation logic.
  - [ ] Secret roll visibility routing (ephemeral vs GM-only).
- [ ] Interactive Roll UI
  - [ ] Build `/roll check:<skill>` slash command with auto-complete.
  - [ ] Build post-roll adjustment bar (`[+1 Circ]`, `[-1 Circ]`, `[Reroll Fortune]`).

---

## Phase 3: Operations, Availability & Mission Matchmaker 📅

- [ ] Availability Micro-Service
  - [ ] Implement `src/models/schedule.py` (availability time-slots & one-time magic tokens).
  - [ ] Build lightweight mobile touch grid with FastAPI & static HTML/CSS.
- [ ] Matchmaking Solver
  - [ ] Implement GM hook submission with availability windows.
  - [ ] Implement compatibility filter (pruning tables with zero schedule overlap).
  - [ ] Implement ranked choice preference matching with participation parity weighting.
- [ ] Table Lifecycle & Scheduling
  - [ ] Table locking $\rightarrow$ Foundry dynamic `party` actor creation.
  - [ ] Pre-calculated overlapping slots displayed in mission thread.
  - [ ] Dynamic localized timestamps (`<t:...:F>`, `<t:...:R>`) and 1-click Google Calendar URL generation.
  - [ ] Automated thread reminder pings (24h and 1h prior).

---

## Phase 4: Fair-Division Economy & Loot Audits 💰

- [ ] Treasure Budgeting
  - [ ] Seed Paizo SF2e "Treasure by Level" encounter budget tables.
  - [ ] Build GM `/loot add` command with inflation threshold auditing.
- [ ] Knaster's Fair-Division Engine
  - [ ] Build item claim board in mission threads (Need/Greed or score allocation).
  - [ ] Implement liquidation formula (50% resale credit dividend calculations).
  - [ ] Atomic settlement execution (depositing dividends, deducting item costs).
- [ ] Salary Escrow
  - [ ] Escrow baseline turn salary upon mission wrap-up.
  - [ ] Structured After-Action Report (AAR) debrief modal.
  - [ ] Release salary escrow and dispatch news alert to `#flotilla-news-wire`.

---

## Phase 5: Post-MVP Polish & Backlog 🔮

- [ ] Sector & Heat Engine
  - [ ] 7 orbital nodes topology and heat decay logic.
  - [ ] Monthly Flotilla movement voting system.
- [ ] BookStack Wiki Integration
  - [ ] Automated REST API page creation for published AARs.
- [ ] Cosmetics & Graphics
  - [ ] CPU-based Pillow "hologram" portrait shader filter.
  - [ ] Dynamic SVG/CairoSVG banner and dossier badge rendering.
