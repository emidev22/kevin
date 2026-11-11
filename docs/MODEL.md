# 🗄️ Database Architecture & Entity Specifications

This document reflects the schema currently implemented in [src/models](../src/models). It is the authoritative description of the data layer that exists in code today.

Important: this is not a specification for a broader future game system. Several larger campaign tables referenced in older planning docs, such as missions, plots, rosters, or compendium tables, are not present in the current implementation and are intentionally called out as future work below.

---

## 1. Current implemented model set

```mermaid
erDiagram
    PLAYERS ||--o{ CHARACTERS : "owns"
    COHORTS ||--o{ CHARACTERS : "groups"
    TURNS ||--o{ COHORT_MILESTONES : "records"
    COHORTS ||--o{ COHORT_MILESTONES : "advances"
    PLAYERS }o--|| COHORTS : "defaults new characters to"

    PLAYERS ||--o{ LEDGER_TRANSACTIONS : "has"
    CHARACTERS ||--|| CHARACTER_ATTRIBUTES : "has"
    CHARACTERS ||--o{ CHARACTER_SKILLS : "has"
    CHARACTERS ||--o{ LEDGER_TRANSACTIONS : "logs"
    TURNS ||--o{ LEDGER_TRANSACTIONS : "tracks"

    PLAYERS {
        uuid id PK
        bigint discord_id UK
        string player_name
        boolean is_gm
        bigint ledger_thread_id "nullable, unique"
        uuid cohort_id FK
        datetime created_at
    }

    COHORTS {
        uuid id PK
        string name UK
        int level
        string description "nullable"
        datetime created_at
    }

    TURNS {
        uuid id PK
        int number UK
        string title "nullable"
        enum status
        datetime started_at
        datetime ended_at "nullable"
        string coordinator_notes "nullable"
        datetime created_at
    }

    COHORT_MILESTONES {
        uuid id PK
        uuid turn_id FK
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
        int credits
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
        uuid turn_id FK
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
- `ledger_thread_id`: `BigInteger | None`, optional and unique
- `cohort_id`: `UUID`, required foreign key to `cohorts.id`, indexed

Relationships:
- `characters`: list of `Character`
- `cohort`: `Cohort` default cohort for the player

Notes:
- This is the Discord-linked human identity record.
- There is no separate account or auth table in the current implementation.

### `Turn`
Defined in [src/models/turn.py](../src/models/turn.py).

Fields:
- `number`: `int`, unique, indexed, required
- `title`: `str | None`, optional
- `status`: `TurnStatus`, default `INTAKE`
- `started_at`: UTC `datetime`, required
- `ended_at`: `datetime | None`, optional
- `coordinator_notes`: `str | None`, optional

Enum values:
- `INTAKE`
- `ACTIVE`
- `WRAPUP`
- `COMPLETED`

Relationships:
- `milestones`: list of `CohortMilestone`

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
- `turn_id`: `UUID`, required, FK to `turns.id`
- `cohort_id`: `UUID`, required, FK to `cohorts.id`
- `reached_level`: `int`, required
- `leveled_at`: UTC `datetime`, required

Relationships:
- `turn`: `Turn`
- `cohort`: `Cohort`

### `Character`
Defined in [src/models/character.py](../src/models/character.py).

Fields:
- `player_id`: `UUID`, required, FK to `players.id`
- `cohort_id`: `UUID`, required, FK to `cohorts.id`
- `name`: `str`, required, indexed
- `credits`: `int`, default `0`, required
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
- `turn_id`: `UUID`, required, FK to `turns.id`
- `resource`: `ResourceType`, default `CREDITS`
- `amount`: `int`, required, signed delta
- `transaction_type`: `TransactionType`, required
- `description`: `str`, required
- `user_notes`: `str | None`, optional
- `authorizer_discord_id`: `BigInteger`, required
- `originating_message_url`: `str | None`, optional
- `ledger_message_id`: `BigInteger | None`, optional

Enum values:
- `ResourceType.CREDITS`, `ResourceType.DOWNTIME`
- `TransactionType.SALARY`, `LOOT`, `TRANSFER`, `DOWNTIME`, `MANUAL`

Notes:
- This is the current ledger/audit model for credits and downtime events.
- The design is append-only transaction history rather than a re-derived balance snapshot.

---

## 4. Mismatches between the older design and the current implementation

The previous design document described a broader future campaign schema than the code currently contains. The key mismatches are:

1. `Player` field naming
   - Old docs described `name`.
   - The code uses `player_name`.

2. Cohort default level
   - Old docs described a default of `5`.
   - The code uses `1`.

3. Skill schema structure
   - Old docs used `skill_slug`, `is_lore`, and a string-like rank model.
   - The code uses `slug`, `skill_type`, integer `rank`, and `has_untrained_improvisation`.

4. Ledger transaction structure
   - Old docs modeled a generic `CREDIT_TRANSACTIONS` table with a simplified transaction type.
   - The code includes `resource`, `transaction_type`, `authorizer_discord_id`, `originating_message_url`, and `ledger_message_id`.

5. Missing tables in the live implementation
   - There are no current models for `PLOTS`, `MISSIONS`, `MISSION_ROSTERS`, or `SYSTEM_COMPENDIUM`.
   - Those are feature ideas or planned future expansions, not current schema.

6. Table naming convention
   - The code automatically pluralizes table names with `BaseTable.__tablename__`.
   - Actual names are plural snake_case forms like `cohort_milestones` and `ledger_transactions`.

---

## 5. Planned but not implemented yet

The following concepts may appear in the broader roadmap but are not part of the current schema:

- GM-controlled plots
- Mission generation and recruitment
- Mission roster tracking
- Compendium or lore references
- Additional resource types beyond credits and downtime

These should be treated as extension layers or future work rather than the source-of-truth schema.

---

## 6. Summary

The current database layer is centered on:

- players and their characters
- campaign turn progression
- cohort milestones and level grouping
- derived skill evaluation
- append-only ledger and resource transactions

That is the model set that exists in the code under [src/models](../src/models), and it is the schema this document describes.
