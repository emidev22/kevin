# Implemented database models

This document describes the campaign schema in [src/models](../src/models). See the [roadmap](../ROADMAP.md) for planned workflows and the [compendium guide](compendium.md) for the implemented compendium schema.

## 1. Current implemented model set

```mermaid
erDiagram
    PLAYERS ||--o{ CHARACTERS : "owns"
    COHORTS ||--o{ CHARACTERS : "groups"
    CYCLES ||--o{ COHORT_MILESTONES : "records"
    CYCLES ||--o{ CYCLE_INTERESTS : "collects"
    PLAYERS ||--o{ CYCLE_INTERESTS : "expresses"
    COHORTS ||--o{ COHORT_MILESTONES : "advances"
    PLAYERS }o--|| COHORTS : "defaults new characters to"

    CHARACTERS |o--o| REGISTRATIONS : "registration record"
    CHARACTERS ||--|| CHARACTER_ATTRIBUTES : "has"
    CHARACTERS ||--o{ CHARACTER_SKILLS : "has"
    CHARACTERS ||--o{ LEDGER_TRANSACTIONS : "logs"
    CYCLES |o--o{ LEDGER_TRANSACTIONS : "tracks"
    CHARACTERS ||--o{ RETRAINING_PROJECTS : "requests"
    CHARACTERS ||--o{ CRAFTING_PROJECTS : "crafts"
    CHARACTERS ||--o{ INVENTORY_DELIVERIES : "receives"
    INVENTORY_DELIVERIES |o--o| CRAFTING_PROJECTS : "fulfills"

    PLAYERS {
        uuid id PK
        bigint discord_id UK
        string player_name
        boolean is_gm
        string foundry_user_id UK "nullable"
        string foundry_folder_id UK "nullable"
        uuid cohort_id FK
        datetime created_at
    }

    REGISTRATIONS {
        uuid id PK
        bigint discord_id
        string name
        boolean is_character
        uuid character_id FK,UK "nullable"
        string state
        bigint reviewer_id "nullable"
        string reason "nullable"
        string foundry_user_id "nullable"
        string foundry_folder_id "nullable"
        string foundry_actor_id "nullable"
        boolean provisioned
        datetime created_at
    }

    COHORTS {
        uuid id PK
        string name UK
        int level
        string description "nullable"
        datetime created_at
    }

    CYCLES {
        uuid id PK
        int number UK
        string title "nullable"
        enum status
        datetime started_at
        datetime ended_at "nullable"
        string coordinator_notes "nullable"
        date start_date "nullable"
        date end_date "nullable"
        string rules "nullable"
        bigint announcement_id "nullable"
        datetime created_at
    }

    CYCLE_INTERESTS {
        uuid id PK
        uuid cycle_id FK
        uuid player_id FK
        datetime created_at
    }

    COHORT_MILESTONES {
        uuid id PK
        uuid cycle_id FK
        uuid cohort_id FK
        int reached_level
        datetime leveled_at
        datetime created_at
    }

    CHARACTERS {
        uuid id PK
        uuid player_id FK
        uuid cohort_id FK
        string name
        string class_name "nullable"
        string species "nullable"
        string foundry_actor_id UK "nullable"
        jsonb foundry_statistics "nullable"
        bigint ledger_thread_id UK "nullable"
        int credits
        int downtime
        int upbs
        enum status
        datetime created_at
    }

    CHARACTER_ATTRIBUTES {
        uuid id PK
        uuid character_id UK,FK
        int str_mod
        int dex_mod
        int con_mod
        int int_mod
        int wis_mod
        int cha_mod
        datetime created_at
    }

    CHARACTER_SKILLS {
        uuid id PK
        uuid character_id FK
        string slug
        string display_name
        enum skill_type
        int rank
        int item_bonus
        string attribute_override "nullable"
        boolean has_untrained_improvisation
        datetime created_at
    }

    LEDGER_TRANSACTIONS {
        uuid id PK
        uuid character_id FK
        uuid cycle_id FK "nullable"
        bigint interaction_id "nullable"
        enum resource
        int amount
        enum transaction_type
        string description
        string user_notes "nullable"
        bigint authorizer_discord_id
        string originating_message_url "nullable"
        bigint ledger_message_id "nullable"
        datetime created_at
    }
```

---

## 2. Base model conventions

### `BaseTable`
The common table base is defined in [src/models/base.py](../src/models/base.py).

Fields:
- `id`: `UUID`, primary key, generated with `uuid4`
- `created_at`: UTC `datetime`, set automatically when a row is created

Table naming behavior:
- `BaseTable.__tablename__` generates plural snake_case names automatically
- Examples:
  - `Character` -> `characters`
  - `CohortMilestone` -> `cohort_milestones`
  - `LedgerTransaction` -> `ledger_transactions`

---

## 3. Entity definitions

### `Player`
Defined in [src/models/player.py](../src/models/player.py).

Fields:
- `discord_id`: `BigInteger`, unique, indexed, required
- `player_name`: `str`, required
- `is_gm`: `bool`, default `False`
- `foundry_user_id`, `foundry_folder_id`: optional, unique Foundry identifiers
- `cohort_id`: `UUID`, required foreign key to `cohorts.id`, indexed

Relationships:
- `characters`: list of `Character`
- `cohort`: `Cohort` default cohort for the player

Notes:
- This is the Discord-linked human identity record.
- There is no separate account or auth table in the current implementation.

### `Registration`
Defined in [src/models/registration.py](../src/models/registration.py).

Records a Discord user's pending or reviewed player or character application. Stores the character link when applicable, reviewer and reason, Foundry provisioning IDs, and provisioning status. The Discord user ID identifies the applicant even before a Player exists.

### `Cycle`
Defined in [src/models/cycle.py](../src/models/cycle.py).

Fields:
- `number`: `int`, unique, indexed, required
- `title`: `str | None`, optional
- `status`: `CycleStatus`, default `INTAKE`
- `started_at`: UTC `datetime`, required
- `ended_at`: `datetime | None`, optional
- `coordinator_notes`: `str | None`, optional
- `start_date`, `end_date`: optional inclusive `date` values; nullable for older records
- `rules`: `str | None`, optional campaign rules or modifiers
- `announcement_id`: `BigInteger | None`, optional Discord announcement message ID

Enum values:
- `INTAKE`
- `ACTIVE`
- `WRAPUP`
- `COMPLETED`

Relationships:
- `milestones`: list of `CohortMilestone`

Cycle commands open a cycle as `ACTIVE`, validate its inclusive date range, and close it as `COMPLETED`. The service serializes lifecycle and interest changes with a PostgreSQL advisory lock. The remaining enum phases are present in the model but are not used as automatic phases by this workflow.

### `CycleInterest`
Defined in [src/models/cycle.py](../src/models/cycle.py). Each row records one registered player's interest in a cycle using required `cycle_id` and `player_id` foreign keys. A unique constraint permits at most one row per player and cycle. Removing interest deletes that row; closing the cycle preserves recorded interest.

### `Mission` and `MissionSlot`

[Mission models](../src/models/mission.py) store the original cycle, eligible cohort, assigned GM Discord ID, title, hook, capacity, cancellation flag, and optional announcement and thread IDs. A cohort merge moves missions to the receiving cohort.

A slot references a player and a mission. Its composite foreign key enforces the mission's cycle, and a unique constraint limits each player to one slot per cycle. The GM assignment consumes no slot. The signup service uses the cycle advisory lock to check capacity and eligibility before changing a slot. Leaving or cancellation removes slots. Cycle closure preserves the final roster. Actual attendance is a separate planned record.

### `Cohort`
Defined in [src/models/cohort.py](../src/models/cohort.py).

Fields:
- `name`: `str`, unique, indexed, required
- `level`: `int`, default `1`, required; currently constrained to `1` through `20`
- `description`: `str | None`, optional

Relationships:
- `characters`: list of `Character`
- `milestones`: list of `CohortMilestone`

Notes:
- The lead progression group is stored here.
- The effective character level is derived from the associated cohort.
- The current level bounds are provisional and centralized as `MIN_LEVEL = 1` and `MAX_LEVEL = 20` in the cohort model.

### `CohortMilestone`
Defined in [src/models/cohort.py](../src/models/cohort.py).

Fields:
- `cycle_id`: `UUID`, required, FK to `cycles.id`
- `cohort_id`: `UUID`, required, FK to `cohorts.id`
- `reached_level`: `int`, required
- `leveled_at`: UTC `datetime`, required

Relationships:
- `cycle`: `Cycle`
- `cohort`: `Cohort`

### `Character`
Defined in [src/models/character.py](../src/models/character.py).

Fields:
- `player_id`: `UUID`, required, FK to `players.id`
- `cohort_id`: `UUID`, required, FK to `cohorts.id`
- `name`: `str`, required, indexed
- `class_name` and `species`: optional character details
- `foundry_actor_id`: optional, unique actor identifier
- `foundry_statistics`: optional JSONB snapshot of the linked actor's prepared Fluxgate statistics
- `ledger_thread_id`: optional, unique Discord forum thread ID
- `credits`, `downtime`, `upbs`: required integer balances, each defaulting to zero and constrained to be nonnegative
- `status`: `CharacterStatus`, default `ACTIVE`

Enum values:
- `ACTIVE`
- `RETIRED`
- `DECEASED`

Database constraint:
- A PostgreSQL partial unique index enforces only one active character per player:
  - `UNIQUE (player_id) WHERE status = 'active'`

Computed behavior:
- `Character.level` returns `self.cohort.level` when present, otherwise `1`
- `Character.skills` returns a dynamic `SkillAccessor`
- `Character.roll_skill(skill_name)` returns `(d20_roll, skill_bonus, total)`

Relationships:
- `player`: `Player`
- `cohort`: `Cohort`
- `attributes`: `CharacterAttributes`
- `skill_entries`: list of `CharacterSkill`
- `transactions`: list of `LedgerTransaction`

### `CharacterAttributes`
Defined in [src/models/attributes.py](../src/models/attributes.py).

Fields:
- `id`: inherited `UUID` primary key
- `created_at`: inherited UTC creation timestamp
- `character_id`: `UUID`, required, unique FK to `characters.id`
- `str_mod`, `dex_mod`, `con_mod`, `int_mod`, `wis_mod`, `cha_mod`
- Each defaults to `0`

Notes:
- This is a one-to-one attribute modifier record: uniqueness on `character_id` prevents multiple records per character.
- It inherits `id`, `created_at`, and automatic table naming from `BaseTable` like the other persisted models.

### `CharacterSkill`
Defined in [src/models/skills.py](../src/models/skills.py).

Fields:
- `character_id`: `UUID`, required, FK to `characters.id`
- `slug`: `str`, required, indexed
- `display_name`: `str`, required
- `skill_type`: `SkillType`, default `CORE`
- `rank`: `int`, default `0`, required
- `item_bonus`: `int`, default `0`, required
- `attribute_override`: `str | None`, optional
- `has_untrained_improvisation`: `bool`, default `False`, required

Enum values:
- `SkillType.CORE`
- `SkillType.LORE`

Rank semantics:
- `0`: untrained
- `1`: trained
- `2`: expert
- `3`: master
- `4`: legendary

Calculated behavior:
- `ProficiencyRank.bonus()` computes bonuses from level and untrained improvisation state.
- `SkillAccessor` supports both `character.skills.athletics` and `character.skills["athletics"]` access patterns.
- Lore entries are normalized such that `medicine_lore` and `medicine` can resolve to the same logical skill when appropriate.

### `LedgerTransaction`
Defined in [src/models/transaction.py](../src/models/transaction.py).

Fields:
- `character_id`: `UUID`, required, FK to `characters.id`
- `cycle_id`: `UUID | None`, optional, FK to `cycles.id`
- `interaction_id`: optional Discord ID, unique per character when present
- `resource`: `ResourceType`, default `CREDITS`
- `amount`: `int`, required, signed delta
- `transaction_type`: `TransactionType`, required
- `description`: `str`, required
- `user_notes`: `str | None`, optional
- `authorizer_discord_id`: `BigInteger`, required
- `originating_message_url`: `str | None`, optional
- `ledger_message_id`: `BigInteger | None`, optional

Enum values:
- `ResourceType.CREDITS`, `ResourceType.DOWNTIME`, `ResourceType.UPBS`
- `TransactionType.GAIN`, `SPEND`, `PURCHASE`, `SALARY`, `LOOT`, `TRANSFER`, `DOWNTIME`, `MANUAL`

Notes:
- The application commits append-only ledger entries and character balance updates in the same transaction. A transfer records both sides atomically.
- Discord receipt publication follows the commit. Its message ID supports retry and reconciliation.
- Mission associations are planned. Ledger entries can currently reference a cycle.

### Downtime projects and deliveries

- [RetrainingProject](../src/models/retraining.py) records the requested change, status, approved cost, days spent, and optional Discord request message. A partial unique index allows one pending project per character. The player can debit the remaining DT using the approval notification. Earlier partial spending remains recorded. A manual `/dt spend` is a separate ledger transaction.
- [CraftingProject](../src/models/crafting.py) stores the selected item, price, check result, and actual DT and UPB costs. A successful check links to a single inventory delivery. A confirmed delivery failure refunds the captured costs.
- [InventoryDelivery](../src/models/inventory_delivery.py) stores the actor, exact item reference, quantity, Discord interaction and requester IDs, Starforge status, and Discord receipt state. For purchases, the linked credit debit uses the delivery's interaction ID and any DT charge is stored on the delivery row. For sales, the delivery stores the quoted payout in `sale_credits`. Confirmed removal credits the original character and writes a sale transaction with the same interaction ID. The terminal delivery update and any payout or refund commit together. If a payment would exceed the balance limit, Kevin records a zero-value activity and a `PendingPayment` for the full amount of that resource. Once it fits, Kevin deletes the pending row and records the balance change and ledger entry in one transaction.
