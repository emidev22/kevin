# 🗄️ Database Architecture & Entity Specifications (`MODEL.md`)

This document serves as the authoritative specification for Kevin's data layer. It details the relational schemas, constraints, field definitions, and mechanical calculation rules implemented via `SQLModel` and PostgreSQL.

---

## 1. Visual Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    %% TIME & PROGRESSION
    TURNS ||--o{ MISSIONS : "occurred during"
    TURNS ||--o{ CREDIT_TRANSACTIONS : "logged during"
    TURNS ||--o{ COHORT_MILESTONES : "leveled up in"

    COHORTS ||--o{ CHARACTERS : "levels & groups"
    COHORTS ||--o{ MISSIONS : "targets (optional)"
    COHORTS ||--o{ COHORT_MILESTONES : "records history"

    %% PLAYERS & ROSTER
    PLAYERS ||--o{ CHARACTERS : "owns (1 active)"
    PLAYERS ||--o{ PLOTS : "authors (as GM)"
    PLAYERS ||--o{ MISSIONS : "runs (as GM)"

    %% CHARACTER MECHANICS & SUBMODELS
    CHARACTERS ||--|| CHARACTER_ATTRIBUTES : "has modifiers"
    CHARACTERS ||--o{ CHARACTER_SKILLS : "has proficiencies & lores"
    CHARACTERS ||--o{ CREDIT_TRANSACTIONS : "owns transaction log"
    CHARACTERS ||--o{ MISSION_ROSTERS : "signs up for"

    %% OPERATIONS & PLOTS
    PLOTS ||--o{ MISSIONS : "spawns"
    MISSIONS ||--o{ MISSION_ROSTERS : "has table roster"

    %% ABSTRACT COMPENDIUM
    SYSTEM_COMPENDIUM ||--o{ CHARACTERS : "references (future)"

    %% TABLE SPECIFICATIONS
    TURNS {
        uuid id PK
        int number UK "1, 2, 3..."
        string title "Turn narrative name"
        enum status "intake | active | wrapup | completed"
        timestamp started_at
        timestamp ended_at "nullable"
        string coordinator_notes
    }

    COHORTS {
        uuid id PK
        string name UK "e.g. Vanguard, Reserves"
        int level "Milestone level (5-15)"
        string description
        timestamp created_at
    }

    COHORT_MILESTONES {
        uuid id PK
        uuid turn_id FK
        uuid cohort_id FK
        int reached_level "Level achieved"
        timestamp leveled_at
    }

    PLAYERS {
        uuid id PK
        bigint discord_id UK
        string name
        boolean is_gm
        bigint ledger_thread_id UK "forum thread ID"
        timestamp created_at
    }

    CHARACTERS {
        uuid id PK
        uuid player_id FK
        uuid cohort_id FK
        string name
        int credits "cached scalar balance"
        enum status "active | retired | deceased"
        timestamp created_at
    }

    CHARACTER_ATTRIBUTES {
        uuid character_id PK,FK
        int str_mod
        int dex_mod
        int con_mod
        int int_mod
        int wis_mod
        int cha_mod
    }

    CHARACTER_SKILLS {
        uuid id PK
        uuid character_id FK
        string skill_slug "e.g. medicine, piloting_lore"
        string display_name "e.g. Medicine, Piloting Lore"
        boolean is_lore
        enum rank "untrained | trained | expert | master | legendary"
        int item_bonus
        string attribute_override "nullable, e.g. cha"
    }

    CREDIT_TRANSACTIONS {
        uuid id PK
        uuid character_id FK
        uuid turn_id FK
        int amount "+/- delta"
        enum tx_type "salary | loot | downtime | trade | gm_adj"
        string description
        bigint authorizer_discord_id
        string originating_message_url
        string user_notes
        timestamp created_at
    }

    PLOTS {
        uuid id PK
        uuid gm_id FK "refers to PLAYERS"
        string title
        string description
        enum status "active | resolved | archived"
        timestamp created_at
    }

    MISSIONS {
        uuid id PK
        uuid gm_id FK "refers to PLAYERS"
        uuid turn_id FK
        uuid plot_id FK "nullable"
        uuid target_cohort_id FK "nullable"
        string title
        enum status "draft | recruiting | locked | completed"
        int max_players
        bigint discord_thread_id
        timestamp created_at
    }

    MISSION_ROSTERS {
        uuid id PK
        uuid mission_id FK
        uuid character_id FK
        enum role "active | standby | dropped"
        boolean salary_claimed
        timestamp joined_at
    }

    SYSTEM_COMPENDIUM {
        string note "Abstract: Classes, Ancestries, Items, Feats"
    }
```

---

## 2. Core Entities & Field Specifications

### 2.1 Abstract Base Entity (`BaseTable`)
All persistent tables inherit from this abstract SQLModel class:
* `id` (`UUID`, Primary Key, `default_factory=uuid4`): Globally unique identifier.
* `created_at` (`DateTime(timezone=True)`, `default_factory=lambda: datetime.now(timezone.utc)`): Immutable creation timestamp.

---

### 2.2 Campaign Chronology & Progression

#### `TURNS`
Represents structured monthly West Marches operational turns (~30 total).
* `id` (`UUID`, PK)
* `number` (`int`, Unique, Indexed): Sequential turn counter (1, 2, 3...).
* `title` (`str`, Nullable): Optional narrative subtitle (e.g., *"The Drift Incursion"*).
* `status` (`Enum: TurnStatus`): Current lifecycle phase:
  * `INTAKE`: Availability grid open; GM mission pitches accepted.
  * `ACTIVE`: Table rosters locked; sessions executing.
  * `WRAPUP`: AAR submission; salary escrow pending; milestone review.
  * `COMPLETED`: Turn archived; read-only.
* `started_at` (`DateTime`): Turn launch timestamp.
* `ended_at` (`DateTime`, Nullable): Closure timestamp.
* `coordinator_notes` (`str`, Nullable): Campaign administrative logs.

#### `COHORTS`
Milestone progression groups. Characters belong to a cohort; **their level is derived directly from the cohort**.
* `id` (`UUID`, PK)
* `name` (`str`, Unique, Indexed): Identifier (e.g., `"Vanguard"`, `"Reserves"`).
* `level` (`int`, Default: `5`): Milestone character level ($5 \text{ to } 15$).
* `description` (`str`, Nullable): Narrative tier context.

#### `COHORT_MILESTONES`
Historical event log of cohort level advancements.
* `id` (`UUID`, PK)
* `turn_id` (`UUID`, FK $\rightarrow$ `TURNS.id`): Turn during which the level-up occurred.
* `cohort_id` (`UUID`, FK $\rightarrow$ `COHORTS.id`): Cohort that advanced.
* `reached_level` (`int`): Target level achieved.
* `leveled_at` (`DateTime`): Timestamp of progression.

---

### 2.3 User & Character Hierarchy

#### `PLAYERS`
Maps human participants (Discord accounts) to the campaign.
* `id` (`UUID`, PK)
* `discord_id` (`BigInt`, Unique, Indexed): Snowflake ID of the Discord user.
* `player_name` (`str`): Server display handle.
* `is_gm` (`bool`, Default: `False`): Grants GM mission creation and plot privileges.
* `ledger_thread_id` (`BigInt`, Unique, Nullable): Snowflake ID of their personal forum thread in `#player-ledgers`.

#### `CHARACTERS`
Individual operational agents.
* `id` (`UUID`, PK)
* `player_id` (`UUID`, FK $\rightarrow$ `PLAYERS.id`, Indexed): Owning player.
* `cohort_id` (`UUID`, FK $\rightarrow$ `COHORTS.id`, Indexed): Progression cohort (governs level).
* `name` (`str`, Indexed): In-game character name.
* `credits` (`int`, Default: `0`): **Materialized scalar cache** of current wealth.
* `status` (`Enum: CharacterStatus`): Lifecycle status (`ACTIVE`, `RETIRED`, `DECEASED`).
* **Constraints:**
  * **Partial Unique Index:** `UNIQUE (player_id) WHERE status = 'active'` (Enforces exactly one active character per player at the database level).
* **Dynamic Property:**
  * `character.level`: Evaluates dynamically via `character.cohort.level`.

---

### 2.4 SF2e Attributes & Skills Submodels

#### `CHARACTER_ATTRIBUTES` (1-to-1 with `CHARACTERS`)
Stores SF2e Remaster Attribute Modifiers.
* `character_id` (`UUID`, PK, FK $\rightarrow$ `CHARACTERS.id`): Owning character.
* `str_mod` (`int`, Default: `0`): Strength modifier.
* `dex_mod` (`int`, Default: `0`): Dexterity modifier.
* `con_mod` (`int`, Default: `0`): Constitution modifier.
* `int_mod` (`int`, Default: `0`): Intelligence modifier.
* `wis_mod` (`int`, Default: `0`): Wisdom modifier.
* `cha_mod` (`int`, Default: `0`): Charisma modifier.

#### `CHARACTER_SKILLS` (1-to-Many with `CHARACTERS`)
Normalized storage for the 16 standard SF2e core skills plus arbitrary Lore skills.
* `id` (`UUID`, PK)
* `character_id` (`UUID`, FK $\rightarrow$ `CHARACTERS.id`, Indexed): Owning character.
* `skill_slug` (`str`, Indexed): Normalized key (e.g., `"athletics"`, `"piloting_lore"`).
* `display_name` (`str`): Pretty-printed title (e.g., `"Athletics"`, `"Piloting Lore"`).
* `is_lore` (`bool`, Default: `False`, Indexed): Distinguishes core skills from custom lores.
* `rank` (`Enum: ProficiencyRank`): Proficiency tier:
  * `UNTRAINED` ($0$)
  * `TRAINED` ($1$)
  * `EXPERT` ($2$)
  * `MASTER` ($3$)
  * `LEGENDARY` ($4$)
* `item_bonus` (`int`, Default: `0`): Gear-based bonus.
* `attribute_override` (`str`, Nullable): Custom governing attribute (defaults to standard mapping or `int` for lores).

---

### 2.5 Economy & Ledger

#### `CREDIT_TRANSACTIONS`
Append-only double-entry audit log for all currency movements.
* `id` (`UUID`, PK)
* `character_id` (`UUID`, FK $\rightarrow$ `CHARACTERS.id`, Indexed): Owning character.
* `turn_id` (`UUID`, FK $\rightarrow$ `TURNS.id`, Indexed): Turn when transaction was executed.
* `amount` (`int`): Credit delta (positive for income, negative for expense).
* `transaction_type` (`Enum: TransactionType`): `SALARY`, `LOOT`, `DOWNTIME`, `TRADE`, `GM_ADJ`.
* `description` (`str`): Reason or context.
* `authorizer_discord_id` (`BigInt`): Discord ID of authorizing GM or bot user.
* `originating_message_url` (`str`, Nullable): Jump URL to originating Discord message.
* `ledger_message_id` (`BigInt`, Nullable): Message ID of receipt posted to player's ledger thread.
* `user_notes` (`str`, Nullable): Player-editable annotation.
* **Constraints:**
  * `Index("idx_char_turn", "character_id", "turn_id")` for turn-windowed pagination.

---

### 2.6 Operations & Narrative

#### `PLOTS`
Long-running narrative arcs authored by GMs.
* `id` (`UUID`, PK)
* `gm_id` (`UUID`, FK $\rightarrow$ `PLAYERS.id`, Indexed): Authoring GM.
* `title` (`str`): Plotline title.
* `description` (`str`): High-level briefing.
* `status` (`Enum: PlotStatus`): `ACTIVE`, `RESOLVED`, `ARCHIVED`.

#### `MISSIONS`
Episodic table contracts posted to the mission board.
* `id` (`UUID`, PK)
* `gm_id` (`UUID`, FK $\rightarrow$ `PLAYERS.id`, Indexed): Assigned GM.
* `turn_id` (`UUID`, FK $\rightarrow$ `TURNS.id`, Indexed): Operational turn.
* `plot_id` (`UUID`, FK $\rightarrow$ `PLOTS.id`, Nullable): Linked narrative arc.
* `target_cohort_id` (`UUID`, FK $\rightarrow$ `COHORTS.id`, Nullable): Target progression tier.
* `title` (`str`): Operation name.
* `status` (`Enum: MissionStatus`): `DRAFT`, `RECRUITING`, `LOCKED`, `COMPLETED`, `CANCELLED`.
* `max_players` (`int`, Default: `4`): Active roster cap.
* `discord_thread_id` (`BigInt`, Unique, Nullable): Thread ID of private mission room.

#### `MISSION_ROSTERS`
Participant join table (Many-to-Many: `MISSIONS` $\leftrightarrow$ `CHARACTERS`).
* `id` (`UUID`, PK)
* `mission_id` (`UUID`, FK $\rightarrow$ `MISSIONS.id`, Indexed)
* `character_id` (`UUID`, FK $\rightarrow$ `CHARACTERS.id`, Indexed)
* `role` (`Enum: RosterRole`): `ACTIVE`, `STANDBY`, `DROPPED`.
* `salary_claimed` (`bool`, Default: `False`): Tracks release of baseline turn salary.
* `joined_at` (`DateTime`): Timestamp for standby queue ordering.

---

## 3. Mathematical & Rule Invariants

### 3.1 SF2e Skill Math Formula
Skill bonuses are **never stored as static totals**. They are evaluated dynamically using:

$$\text{Proficiency Bonus} = \begin{cases} 0 & \text{Rank} = \text{UNTRAINED} \\ \text{Cohort Level} + 2 & \text{Rank} = \text{TRAINED} \\ \text{Cohort Level} + 4 & \text{Rank} = \text{EXPERT} \\ \text{Cohort Level} + 6 & \text{Rank} = \text{MASTER} \\ \text{Cohort Level} + 8 & \text{Rank} = \text{LEGENDARY} \end{cases}$$

$$\text{Total Skill Bonus} = \text{Attribute Mod} + \text{Proficiency Bonus} + \text{Item Bonus}$$

*Changing `cohort.level` automatically updates all calculated bonuses across the cohort in real time.*

### 3.2 Materialized Balance Cache & Write-Time Reconciliation
`Character.credits` is strictly a read-cache populated directly from the append-only ledger.

**Invariant Rule (Reconciliation on Write):**
Whenever a transaction is inserted into `CREDIT_TRANSACTIONS`, the database executes:
$$\text{Character.credits} = \sum_{\text{tx} \in \text{CreditTransactions}} \text{tx.amount}$$
within the exact same database transaction before committing. 
This guarantees that reads (`/sheet`, `/ledger balance`) remain instant $O(1)$ lookups while ensuring the cache is mathematically incapable of drifting from the audit log.

---

## 4. Query & Concurrency Standards

1. **No Lazy Loading in Async Engine:**
   All queries accessing related entities (`character.attributes`, `character.skill_entries`, `character.cohort`) must explicitly eager-load using `sqlalchemy.orm.selectinload`.
2. **Atomic Ledger Mutations:**
   Every credit modification must insert into `CREDIT_TRANSACTIONS` and update `CHARACTERS.credits` within the same database transaction.
3. **One Active Character Guarantee:**
   Enforced natively by PostgreSQL via partial indexing (`idx_one_active_character_per_player`).
