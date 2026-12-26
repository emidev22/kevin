# Kevin project roadmap

Kevin supports Spacemarch, a persistent Starfinder 2e campaign with rotating mission groups and multiple GMs. The [README](README.md) describes the working bot and local setup. [AGENTS.md](AGENTS.md) records the repository handoff and verification status. [The model reference](docs/MODEL.md) describes the implemented schema.

## Current priority: character management

The campaign owner has prioritized making Kevin useful for managing characters from Discord. Focus the next implementation work on character statistics and checks, downtime and crafting, resource ledgers, and inventory controls, together with the character lifecycle and Foundry integration those workflows depend on. Verify and improve existing capabilities as well as filling missing ones. Foundry remains authoritative for character sheets and inventory; Kevin owns campaign resource balances and their ledger.

The sections below retain the broader roadmap and do not indicate priority by their section numbers. Cycles, missions and scheduling remain planned, but do not take precedence over character management for the current work. Exact sequencing within character management can be chosen based on dependencies and campaign-owner direction; unresolved rules and workflows still require a decision before implementation.

The first downtime commands cover **Earn Income, Retraining, and Craft**. One DT is one day. Retraining defaults to 7 DT. GMs can override the cost on approval, and players apply completed changes in Foundry. Craft uses the catalog price in UPBs and player confirmation of prerequisites. Eligibility, materials and costs are candidates for campaign configuration.

The first Earn Income workflow is self-service. Players select a trained Crafting, Performance or Lore skill from their imported statistics and spend DT for one block of work. Kevin rolls once for the block and records pay in the ledger. Automatic tasks use the active character's campaign level and its standard DC. Keep task level and payout level distinct. Future job selection can add custom DCs, level limits and GM-posted jobs. Automatic feat effects require a way to verify applicable feats. The current Foundry statistics export includes skill ranks and modifiers but has no feat list. See the [Earn Income rules](https://2e.aonsrd.com/actions/47-earn-income).

## Application boundaries

- **Kevin** runs on Python and discord.py. PostgreSQL owns campaign identity, permissions, consent, cohorts, cycles, missions, GM assignments, signups, attendance, scheduling decisions, and character resource balances and transactions.
- **Discord** is the primary interface. Use slash commands for quick actions, forms for structured input, and buttons or selects for mission signup. Command responses are public unless the campaign owner approves an ephemeral response; cycle interest confirmations are ephemeral. Store IDs for persistent announcements and threads so they can be updated in place.
- **Foundry v14 and Starfinder 2e** own the character sheet, inventory, equipment, and calculated statistics in one world. Starforge deploys Foundry and its REST middleware together and installs Fluxgate. Kevin connects to the middleware through its built-in Python client. Use browserless document operations where supported and an initialized Foundry client for system preparation. Inspect supported operations before extending the integration.
- **Timeful** owns availability responses and visualization. Use the existing fork's authenticated REST and WebSocket interfaces and stable external IDs. Read `KEVIN_INTEGRATION.md` and inspect the server before building the client.
- **Infosphere** owns campaign documentation. Kevin's AoN reference compendium supplies rules and source links. The Foundry-backed Shop Catalog supplies exact item UUIDs and equipment metadata for inventory workflows.

## 1. Resolve alignment gaps and verify existing workflows

The cross-project [TDD alignment map](../toremical/ALIGNMENT.md) records observed implementation differences, missing capabilities, decisions, and verification. Address cohort progression gaps before relying on mission-aware advancement. Confirm the treatment of historical characters and Vanguard merges with the campaign owner.

GM and non-GM registration paths worked in the live test, and cycle creation and announcement publication were exercised after fixing the bot's channel access. Verify Foundry outage recovery, automatic character registration, ledger forum creation and membership, retirement or death, and a subsequent character. Check the three resource groups, permissions, both sides of transfers, receipt recovery, interaction retries, and concurrent transfers. Cycle interest toggling, live count updates, extensions, closing, timestamp rendering, and both date formats still need a complete end-to-end pass after the latest changes.

Player approval activates membership and provisions a passwordless personal Foundry player account and folder for every player, including GMs. Users with a configured GM role are approved automatically on registration. GMs also have access to a separate GM account. External Discord authentication protects Foundry access. Character registration provisions a blank named actor in the player's folder and activates the linked Kevin character. The player edits the actor in Foundry and discusses the statblock directly with the GM. Keep one active Kevin character per player and preserve retired or deceased characters, actor links, and ledgers.

Credits, downtime, and UPBs share one append-only ledger. Players can inspect, gain, and spend their own resources. Authorized GMs can adjust another player's resources using the same gain and spend commands with an optional comment. Credits and UPBs can transfer atomically between active characters. Direct downtime spending remains available alongside the built-in activities. GM-defined activities are planned. Keep UPBs solely in Kevin. Record mission associations on reward transactions when the mission model exists.

## 2. Build cycles, mission publication, and participation

- A GM opens a cycle with an inclusive date range. Kevin posts to the configured cycle channel, mentions the configured player role, and collects interest using a button; the announcement and `/cycle status` show counts by cohort. Interest confirmations are ephemeral. Dates use `dd-mm` for the next occurrence or `dd-mm-yyyy` for an exact date; the campaign time zone determines 00:00 start and 23:59 end timestamps. Closing marks the announcement closed and removes its button. Cycle history remains after closure. Complete live verification, Cyclotron creation, inactivity checks and closure summaries remain pending. If Discord accepts a message but its ID cannot be saved, a retry can create a duplicate; the owner accepts deleting the duplicate manually.
- Cohorts are persistent campaign groups. Kevin supports viewing cohort counts and levels, GM assignment and level changes, and administrator creation and merging. Cohort roster views and the advancement gaps in the alignment map remain to be addressed.
- A GM drafts a mission with a title, hook, cohort, capacity, and assigned GM. Publish it with current slots and roster through an interactive Discord announcement and a persistent discussion thread. Update the existing presentation when mission details, roster, or schedule change.
- Implement join, leave, and switch as transactional operations, with at most one ordinary slot per player per cycle and no waitlists. Switching releases the old slot only if the new slot can be claimed. Enforce capacity under concurrent joins. Mission participation belongs to the player and survives character death. Keep GM assignment separate so a GM may run multiple missions and also occupy one ordinary player slot. Support authorized roster adjustments and GM reassignment.
- Record cancellation explicitly. On completion, the GM records actual attendance separately from signups. Retain prior participation and support queries for the last mission attended. Make completion and rewards safe to retry.

## 3. Connect Timeful and confirm schedules

Create one shared Timeful schedule per cycle. Provide the availability link in Discord, including privately where appropriate. Players authenticate with Discord, enter availability manually, and can edit it at any time. Personal Google Calendar synchronization is optional.

Derive mission views from the shared responses filtered to signed-up players and the assigned GM. Use Timeful's existing mission filters, including deduplication and the adjusted heatmap denominator for combined rosters. Refresh recommendations when availability, roster, or GM assignment changes. Show partial attendance and who can attend. Flag slots without the assigned GM as unavailable for ordinary scheduling. Keep scoring replaceable.

The GM confirms the final slot. Kevin persists it, updates the Discord announcement and discussion, and creates the Google Calendar event. Event creation does not require each participant to authorize Google Calendar.

## 4. Extend campaign administration and consent

GMs have equal campaign authority. Keep technical and infrastructure administration separate. Enforce permissions in application services using configured Discord roles and campaign state. Support suspension, removal, and reinstatement with an audit record of who acted and why. Privately notify the affected player and prevent suspended or removed players from participating in active missions while retaining their history.

A consent form is being prepared, potentially in Google Forms. The Foundry access DM contains a placeholder notice. The existing standalone validator can support future integration. Decide form collection and integration when the form is ready.

## 5. Import character statistics and add Discord rolls

Kevin accepts Fluxgate’s prepared statistics JSON through `/character import` and stores it for the active character after checking the linked actor ID. The snapshot includes attributes, skills and Lore, saves, Perception, AC and modifier breakdowns. `/roll check` uses the exported check modifier plus an optional net situational adjustment. It shows the export date and calculates a degree of success when a DC is supplied. `/roll d20` works without a snapshot. Foundry remains authoritative for system calculations.

Character import and rolls were exercised in the development guild. Next, show the relevant cached stats in the text-based character view and decide the stale-data policy and workflow for manual skill bonus edits.

Keep information screens text-based for now. A future presentation enhancement is to render compact character cards with a picture and statistics, styled with a CRT or hologram effect. The visual treatment and card-generation approach are not yet decided.

## 6. Connect the Shop Catalog, inventory, and rewards

The [Shop Catalog](docs/foundry.md#shop-catalog) already imports physical items
from Foundry, including descriptions and images. Use `src.application.shop_catalog`
for equipment search and exact UUID lookup. Use the [AoN reference
compendium](docs/compendium.md) for Discord rules lookup and optional source
links, including when multiple Foundry variants share one reference page.

`/buy` quotes listed equipment at the catalog price in credits per copy for characters at or above the item’s level. Players can specify an amount. Uncommon and rare items cost 1 DT per purchase regardless of amount. Confirmation charges the ledger and queues the exact item for Foundry delivery. Add location, event, special stock and approval rules after the initial purchase workflow is verified live. Use the same Foundry UUID for reward grants, loot claims, and inventory delivery.

`/sell` quotes half the total catalog price and pays after confirmed Foundry removal. Verify a partial stack sale and a failed removal live. Location pricing remains open.

Players can view their own live Foundry inventory. GMs can also view another player's inventory. Anyone in the campaign server can grant or remove items for either character. Kevin persists and tracks delivery requests using stable operation IDs. Fluxgate applies queued changes from eligible Foundry browsers. Confirmed failed purchases and crafting deliveries generate compensating ledger entries. The live inventory check showed 11 entries on one page with stack quantities and item details. Verify multiple pages and GM targeting in Discord. Earn Income, Retraining, Craft, and Buy still need a live Discord acceptance pass. For Craft and Buy, also verify delivery and refunds against a disposable Foundry world.

Use actual mission attendees as the initial eligible recipients for rewards and loot. Approval of the party report releases the base allowance. Settle GM-approved loot separately using the TIC compensation formula, with rounding still open.

## 7. Integrate XWiki

Inspect the deployment and API before writing the client. Let players search campaign information from Discord and receive relevant results, excerpts where available, and direct page links. Put authentication and API details behind the XWiki client. Associate mission reports with completed missions and publish them once the template and publication workflow are agreed.

## Open campaign decisions

- Consent questions, answer categories, and access policy.
- Cohort progression during ongoing missions, historical characters, Vanguard merges, and mission demand weighting.
- Scheduling recommendation scoring and notification or reminder policy.
- Salary calculation and distribution.
- Any future starting resource rule requires GM agreement. New characters start with zero credits, downtime, and UPBs.
- UPB acquisition, transfer-specific rules, expanded crafting configuration, and conversion. Player-to-player UPB transfers are allowed.
- Loot compensation rounding and equipment price conversion.
- Mission report template and XWiki publication workflow.

Ask the campaign owner before settling an ambiguous workflow, permission, campaign rule, or automation trigger. Record confirmed decisions in the TIC specification alongside the implementation change.

## Implementation constraints

Use application services for business rules and PostgreSQL constraints and transactions for invariants. Preserve approved state when Discord or external integrations fail. Store enough information to reconcile external effects and make provisioning, signup, completion, rewards, and inventory operations safe to retry. Keep integrations behind their own clients and use test doubles when testing unavailable services. Verify permissions, resource consistency, capacity, and replay handling as those workflows are developed. Deploy only with explicit permission.

V1 focuses on campaign operations. Out of scope are Discord character creation and build validation, automatic leveling and individual XP, attendance penalties, combat tracking, a second inventory or availability store, automatic GM provisioning or retirement, multiple Foundry worlds, a second scheduling bot, mandatory Google authorization, Foundry server-side code injection, additional resources, automatic conversion and crafting before requirements are agreed, general-purpose wiki editing, other wiki platforms, AI lore answers, and narrative, NPC, social, or polling automation.
