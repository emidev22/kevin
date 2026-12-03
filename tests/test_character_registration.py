from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from src.application import onboarding
from src.integrations.foundry import APIError, TransportError
from src.models.character import Character
from src.models.registration import Registration


@pytest.mark.asyncio
async def test_registration_recovers_actor_and_activates_character_on_retry(monkeypatch):
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_MIDDLEWARE_URL", "https://middleware.example")
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_ACCESS_URL", "https://foundry.example")
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_API_KEY", SecretStr("test"))
    monkeypatch.setattr(onboarding, "lock_member", AsyncMock())
    player = SimpleNamespace(id=uuid4(), cohort_id=uuid4(), foundry_user_id="user", foundry_folder_id="folder")
    monkeypatch.setattr(onboarding.PlayerService, "get_by_discord_id", AsyncMock(return_value=player))
    monkeypatch.setattr(onboarding.PlayerService, "get_active_character", AsyncMock(return_value=None))
    session = MagicMock()
    session.commit = AsyncMock()
    session.flush = AsyncMock()

    records = []
    session.add.side_effect = records.append
    result = MagicMock()
    result.one_or_none.side_effect = lambda: records[0] if records else None
    session.exec = AsyncMock(return_value=result)
    session.get = AsyncMock(side_effect=lambda *args, **kwargs: records[0])

    client = MagicMock()
    client.__aenter__.return_value = client
    monkeypatch.setattr(onboarding, "FoundryClient", MagicMock(return_value=client))

    actor = SimpleNamespace(id=None, folder_id="folder", ownership={"user": 3})

    async def create_actor(**values):
        session.commit.assert_awaited()
        actor.id = values["id"]
        raise TransportError("response lost after actor creation")

    client.actors.get = AsyncMock(side_effect=[APIError(404, "not_found", ""), actor])
    client.actors.create = AsyncMock(side_effect=create_actor)
    with pytest.raises(TransportError):
        await onboarding.register_character(session, 2, "Pilot")

    draft = records[0]
    assert isinstance(draft, Registration)
    assert draft.state == "provisioning"
    assert not draft.provisioned
    assert len(records) == 1
    client.actors.create.assert_awaited_once_with(id=actor.id, name="Pilot", folder_id="folder", owner_id="user")

    character = await onboarding.register_character(session, 2, "Pilot")
    assert client.actors.create.await_count == 1
    assert draft.provisioned
    assert draft.state == "registered"
    assert records == [draft, character]
    assert isinstance(character, Character)
    assert character.foundry_actor_id == actor.id
    assert draft.character_id == character.id
