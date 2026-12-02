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
