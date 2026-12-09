"""Exercise Kevin's client against Starforge without a live Foundry world."""

import httpx
import pytest

from src.integrations.foundry import APIError, FoundryClient


class FoundryDocuments:
    """In-memory Foundry document operations for the provisioning contract."""

    def __init__(self):
        self.records = {}

    async def documents(self, kind, action, **operation):
        if action == "create":
            assert operation["keepId"] is True
            (record,) = operation["data"]
            self.records[kind, record["_id"]] = record
            return [record]

        assert action == "get"
        record = self.records.get((kind, operation["query"]["_id"]))
        return [record] if record is not None else []


@pytest.mark.asyncio
async def test_starforge_provisioning_contract():
    app_module = pytest.importorskip("kevin_foundry_api.app", exc_type=ModuleNotFoundError)
    middleware = app_module.create_app()
    middleware.state.api_key = "test-key"
    middleware.state.transport = FoundryDocuments()

    transport = httpx.ASGITransport(app=middleware)
    user_id = "0000000000000001"
    folder_id = "0000000000000002"
    actor_id = "0000000000000003"
    async with FoundryClient("http://tongs.test", "test-key", transport=transport) as client:
        with pytest.raises(APIError) as error:
            await client.users.get(user_id)
        assert (error.value.status_code, error.value.code) == (404, "not_found")
        assert (await client.users.create(id=user_id, name="Player")).role == 1
        assert (await client.folders.create(id=folder_id, name="Characters")).id == folder_id
        actor = await client.actors.create(id=actor_id, name="Character", folder_id=folder_id, owner_id=user_id)
        assert actor.id == actor_id
        assert actor.folder_id == folder_id
        assert actor.ownership[user_id] == 3

        assert (await client.users.get(user_id)).id == user_id
        assert (await client.folders.get(folder_id)).id == folder_id
        assert await client.actors.get(actor_id) == actor

    async with FoundryClient("http://tongs.test", "wrong-key", transport=transport) as client:
        with pytest.raises(APIError) as error:
            await client.users.get(user_id)
        assert (error.value.status_code, error.value.code) == (401, "unauthorized")


@pytest.mark.asyncio
async def test_starforge_compendium_rarity_contract():
    app_module = pytest.importorskip("kevin_foundry_api.app", exc_type=ModuleNotFoundError)
    pack_id = "sf2e.equipment"

    class FoundryEquipment:
        async def world(self):
            return {"packs": [{"id": pack_id, "label": "Equipment", "type": "Item"}]}

        async def documents(self, kind, action, **operation):
            assert (kind, action, operation["pack"], operation["index"]) == ("Item", "get", pack_id, True)
            assert "system.traits.rarity" in operation["indexFields"]
            return [
                {
                    "_id": "0000000000000001",
                    "name": "Toolkit",
                    "type": "equipment",
                    "system": {"traits": {"rarity": "uncommon"}, "price": {"value": {"sp": 20}}},
                }
            ]

    middleware = app_module.create_app()
    middleware.state.api_key = "test-key"
    middleware.state.transport = FoundryEquipment()
    async with FoundryClient("http://tongs.test", "test-key", transport=httpx.ASGITransport(app=middleware)) as client:
        (item,) = await client.compendiums.index(pack_id)
        assert (item.name, item.rarity) == ("Toolkit", "uncommon")


@pytest.mark.asyncio
async def test_starforge_compendium_image_contract():
    app_module = pytest.importorskip("kevin_foundry_api.app", exc_type=ModuleNotFoundError)
    middleware = app_module.create_app()
    middleware.state.api_key = "test-key"
    image_path = "icons/example image.webp"
    image = b"RIFF-test-WEBP"

    def upstream(request):
        assert request.url.host == "foundry.test"
        assert request.url.path == f"/{image_path}"
        return httpx.Response(200, content=image, headers={"content-type": "image/webp"})

    async with (
        httpx.AsyncClient(base_url="http://foundry.test", transport=httpx.MockTransport(upstream)) as assets,
        FoundryClient("http://tongs.test", "test-key", transport=httpx.ASGITransport(app=middleware)) as client,
    ):
        middleware.state.asset_client = assets
        assert await client.compendiums.image(image_path) == ("image/webp", image)
        for path in ("https://example.test/a.webp", "icons/%2e%2e/assets/a.webp", "icons/private.json"):
            with pytest.raises(APIError) as error:
                await client.compendiums.image(path)
            assert (error.value.status_code, error.value.code) == (422, "invalid_image_path")
