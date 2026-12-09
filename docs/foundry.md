# Foundry deployment and compatibility

Kevin ships the Starforge REST client in `src/integrations/foundry/`. Kevin's
container builds from its own checkout and uses the dependencies in
`uv.lock`. There is no client package to publish or install separately.

## Runtime layout

```mermaid
flowchart LR
    Player -->|HTTPS through access gateway| Foundry
    Kevin -->|Private HTTP and bearer key| Starforge[Starforge middleware]
    Starforge -->|Private Foundry URL and integration account| Foundry
    Module[Fluxgate browser module] --- Foundry
```

1. Deploy Foundry VTT and its middleware together using the Starforge
   Compose stack. For a fresh setup, start Foundry first, install Starfinder
   Second Edition, and launch the world. The stack builds and installs the
   module under Foundry's `Data/modules/kevin-fluxgate/` before Foundry starts.
   Enable it in the world once under **Manage Modules**.
2. Create a dedicated password-protected GM integration account in the
   world. Set Starforge's `FOUNDRY_USER_ID`, `FOUNDRY_INTEGRATION_PASSWORD`, and
   a separate random `MIDDLEWARE_API_KEY`. The Compose stack connects
   the middleware to Foundry at `http://foundry:30000`. Use one middleware
   worker and replica per world.
3. Attach Kevin's bot container to the external network named by Starforge's
   `FOUNDRY_DOCKER_NETWORK` (default `foundry`). Kevin also keeps its default
   network for PostgreSQL. Use a Compose override or your deployer's network
   settings to persist the attachment.

   ```yaml
   services:
     bot:
       networks:
         - default
         - foundry

   networks:
     foundry:
       external: true
       name: foundry
   ```

4. Set Kevin's `FOUNDRY_MIDDLEWARE_URL` to the private middleware URL, such as
   `http://middleware:8080` on the shared network. Set `FOUNDRY_API_KEY` to
   the same value as Starforge's `MIDDLEWARE_API_KEY`. Set
   `FOUNDRY_ACCESS_URL` to the player-facing HTTPS URL behind the access
   gateway. Kevin includes this URL in player messages.

Create the external Docker network once if the deployment does not already
provide it. The middleware has no host port. Kevin connects over the Docker
network. On separate hosts, use a privately
routable connection and keep the middleware off the public internet.
Protect the player-facing Foundry route with the campaign's access gateway
before using Kevin's passwordless player provisioning.

## Compatibility checks

With sibling `kevin` and `starforge` checkouts, run this from Kevin. The
middleware is installed into a temporary uv environment for the test only.

```sh
uv run --with ../starforge/middleware pytest -q tests/test_starforge_contract.py tests/test_foundry_export.py
```

For a different layout, set `STARFORGE_ROOT` to the Starforge checkout and pass the
same checkout's `middleware/` path to `--with`.
The contract check runs Kevin's client against the real FastAPI routes with
fake Foundry document storage. The export checks use Starforge's published schema
and example. Run these checks when either side changes the REST payloads or
the export format.

After deploying, check the middleware's `/api/v1/health` endpoint, then call
`/api/v1/status` with the bearer key and confirm it reports `connected: true`
and the expected Foundry, world, and system versions. Verify provisioning
from Kevin in a development guild and disposable Foundry world before relying
on it in the campaign.

## Shop Catalog

The **Shop Catalog** is Kevin's Foundry-backed equipment index for `/buy`.
Use it for exact inventory items and use the [AoN reference
compendium](compendium.md) for rules lookup. The `foundry_compendium_items`
table stores physical items from Foundry. Each row keeps
the Foundry UUID, pack ID, name, type, level, rarity, raw price, description HTML,
image path, and last successful sync time. The separate
`foundry_compendium_images` table stores the original image bytes and MIME
type once per Foundry path. Foundry remains the authoritative item source.

After applying Alembic migrations, run these commands from Kevin's
configured environment. On the combined stack, prefix them with
`docker compose exec bot` from the hub checkout.

```sh
uv run python -m src.shop_cli sync
uv run python -m src.shop_cli search medpatch --limit 5
uv run python -m src.shop_cli show ITEM_UUID
```

Sync defaults to `sf2e.equipment`. Repeat `--pack PACK_ID` to refresh
selected packs in one transaction. After upgrading Starforge and applying
Kevin's purchase rarity migration, sync the catalog to populate rarity for
existing items. Purchases require a known rarity. A failed refresh preserves
the previous catalog. When an item disappears from a refreshed pack, it is delisted
and retained by UUID. Search reads PostgreSQL and works while Foundry
is offline. A missing source image is reported during sync. If its file was
cached earlier, the previous copy remains available.

### Character workflow acceptance

Use a development Discord guild and disposable Foundry characters with imported
statistics and known balances. Check the character's Discord ledger for debits
and refunds and the linked actor for delivered items.

| Try | Expected result |
| --- | --- |
| Run `/dt earn-income` for multiple days with a trained skill | One check sets the pay rate. The ledger shows days spent and any credits earned. A critical failure spends only one day. |
| Use `/dt retrain`, approve it as a GM, then use the player's payment button | The request appears in the ledger's pending approvals. Approval updates the request and notifies the player. The default cost is 7 DT and a GM can choose a different cost with the approval button. The payment button records the DT debit once. The player edits the Foundry sheet. |
| Preview `/craft`, then confirm | The preview spends nothing. Confirmation records one roll and the stated costs for its outcome. Success delivers one item. A confirmed delivery failure refunds the actual DT and UPBs spent. |
| Buy eight copies of an uncommon or rare consumable with `amount:8` | One confirmation debits eight unit prices in credits and 1 DT. The Foundry operation delivers eight copies. Repeating with a common item costs no DT. A confirmed delivery failure refunds the charges. |

### Cached images

To extract a cached image, use the item UUID and an output path with the
appropriate extension:

```sh
uv run python -m src.shop_cli image ITEM_UUID item.webp
```

In Python, use `src.application.shop_catalog.search_items(session, name)` to
browse, `get_item(session, item_uuid)` to select the exact Foundry variant,
and `get_image(session, item_uuid)` to read its cached image. Only
`sync_packs(session, client, pack_ids)` contacts Foundry.

A listed item is present in a synced source pack. Purchase eligibility,
stock, and price calculation are separate decisions. This prototype
preserves Foundry's price object without converting denomination fields
or package quantities to a per-item credit price.
