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
same checkout's `middleware/` path to `--with`. Expect four passing tests.
The contract check runs Kevin's client against the real FastAPI routes with
fake Foundry document storage. The export checks use Starforge's published schema
and example. Run these checks when either side changes the REST payloads or
the export format.

After deploying, check the middleware's `/api/v1/health` endpoint, then call
`/api/v1/status` with the bearer key and confirm it reports `connected: true`
and the expected Foundry, world, and system versions. Verify provisioning
from Kevin in a development guild and disposable Foundry world before relying
on it in the campaign.
