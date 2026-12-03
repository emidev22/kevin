from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from src.application import onboarding
from src.integrations.foundry import APIError, TransportError
from src.models.registration import Registration


@pytest.mark.asyncio
async def test_approval_reserves_foundry_setup_for_gm(monkeypatch):
    monkeypatch.setattr(onboarding, "can_review", lambda *args: True)
    monkeypatch.setattr(onboarding, "lock_member", AsyncMock())
    monkeypatch.setattr(
        onboarding.CohortService, "get_default_cohort", AsyncMock(return_value=SimpleNamespace(id=uuid4()))
    )
    application = Registration(discord_id=123, name="GM", state="pending")
    result = MagicMock()
    result.one_or_none.return_value = application
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    assert await onboarding.review(session, 123, 456, 1, {2}, is_gm=True) == "Application approved."
    assert application.foundry_user_id
    assert application.foundry_folder_id
    assert application.state == "approved"


@pytest.mark.asyncio
async def test_gm_registration_automatically_approves_pending_application(monkeypatch):
    monkeypatch.setattr(onboarding, "lock_member", AsyncMock())
    monkeypatch.setattr(onboarding.PlayerService, "get_by_discord_id", AsyncMock(return_value=None))
    monkeypatch.setattr(
        onboarding.CohortService, "get_default_cohort", AsyncMock(return_value=SimpleNamespace(id=uuid4()))
    )
    application = Registration(discord_id=123, name="GM", state="pending")
    result = MagicMock()
    result.first.return_value = application
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    assert await onboarding.apply(session, 123, "GM", auto_approve=True) == "Application approved."
    assert application.state == "approved"
    assert application.foundry_user_id and application.foundry_folder_id
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_existing_approved_player_missing_setup_is_queued():
    application = Registration(discord_id=123, name="GM", state="approved", provisioned=True)
    player = SimpleNamespace(foundry_user_id=None, foundry_folder_id=None)
    result = MagicMock()
    result.all.return_value = [(application, player)]
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    await onboarding.queue_missing_player_setups(session)
    assert application.foundry_user_id
    assert application.foundry_folder_id
    assert not application.provisioned
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_player_provisioning_retries_the_same_ids_after_disconnection(monkeypatch):
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_MIDDLEWARE_URL", "https://middleware.example")
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_ACCESS_URL", "https://foundry.example")
    monkeypatch.setattr(onboarding.settings, "FOUNDRY_API_KEY", SecretStr("test"))
    monkeypatch.setattr(onboarding, "lock_member", AsyncMock())
    application = Registration(
        discord_id=123,
        name="Pilot",
        state="approved",
        foundry_user_id="a" * 16,
        foundry_folder_id="b" * 16,
    )
    user = SimpleNamespace(id=application.foundry_user_id, role=1)
    folder = SimpleNamespace(id=application.foundry_folder_id)
    player = SimpleNamespace(foundry_user_id=None, foundry_folder_id=None)
    monkeypatch.setattr(onboarding.PlayerService, "get_by_discord_id", AsyncMock(return_value=player))

    client = MagicMock()
    client.__aenter__.return_value = client
    client.users.get = AsyncMock(side_effect=[APIError(404, "not_found", ""), user])
    client.users.create = AsyncMock(return_value=user)
    client.folders.get = AsyncMock(side_effect=[TransportError("offline"), APIError(404, "not_found", "")])
    client.folders.create = AsyncMock(return_value=folder)
    monkeypatch.setattr(onboarding, "FoundryClient", MagicMock(return_value=client))

    session = MagicMock()
    session.get = AsyncMock(return_value=application)
    session.commit = AsyncMock()
    assert not await onboarding.provision_documents(session, application, player)
    assert application.provision_attempts == 1
    assert application.provision_error == "TransportError"
    assert not application.provisioned
    assert player.foundry_user_id is None
    session.commit.assert_awaited_once()

    cutoff = datetime.now(UTC) - timedelta(seconds=1)
    assert await onboarding.retry_player_setup(session, application.id, cutoff) is None
    assert client.users.get.await_count == 1

    cutoff = datetime.now(UTC)
    assert await onboarding.retry_player_setup(session, application.id, cutoff) is application
    assert application.provisioned
    assert application.provision_attempts == 2
    assert application.provision_error is None
    assert player.foundry_user_id == application.foundry_user_id
    assert player.foundry_folder_id == application.foundry_folder_id
    client.users.create.assert_awaited_once_with(id=application.foundry_user_id, name="Pilot")
    client.folders.create.assert_awaited_once_with(id=application.foundry_folder_id, name="Pilot")
    assert await onboarding.retry_player_setup(session, application.id, datetime.now(UTC)) is None
