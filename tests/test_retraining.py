"""Verify that approval and retraining charges stay tied to a project."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import retraining
from src.models.retraining import RetrainingProject


@pytest.mark.asyncio
async def test_approval_checks_request_identity_and_can_override_cost(monkeypatch):
    session = MagicMock(commit=AsyncMock())
    project = RetrainingProject(character_id=uuid4(), change="Swap a skill feat", days_required=7)
    monkeypatch.setattr(retraining, "can_review", lambda *_: True)
    monkeypatch.setattr(retraining, "lock_member", AsyncMock())
    monkeypatch.setattr(
        retraining.ledger, "active_character", AsyncMock(return_value=SimpleNamespace(id=project.character_id))
    )
    monkeypatch.setattr(retraining, "latest", AsyncMock(return_value=project))

    inputs = {"guild_id": 1, "role_ids": {2}, "player_id": 3, "cost": 10}
    with pytest.raises(retraining.ledger.LedgerError, match="does not match"):
        await retraining.review(session, request_code="wrong", **inputs)
    assert (project.status, project.days_required) == ("pending", 7)
    session.commit.assert_not_awaited()

    await retraining.review(session, request_code=project.id.hex[:8], **inputs)
    assert (project.status, project.days_required) == ("approved", 10)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_spending_completes_request_and_replay_does_not_charge_again(monkeypatch):
    character = SimpleNamespace(id=uuid4(), downtime=8)
    project = RetrainingProject(
        character_id=character.id, change="Swap a skill", days_required=7, days_spent=5, status="approved"
    )
    lookup = MagicMock()
    lookup.first.side_effect = [None, None, uuid4()]
    session = MagicMock(exec=AsyncMock(return_value=lookup), commit=AsyncMock())
    monkeypatch.setattr(retraining, "lock_member", AsyncMock())
    monkeypatch.setattr(retraining.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(retraining, "latest", AsyncMock(return_value=project))

    with pytest.raises(retraining.ledger.LedgerError, match="1 to 2 DT"):
        await retraining.spend(session, discord_id=11, days=3, interaction_id=42)
    assert (project.days_spent, character.downtime) == (5, 8)
    session.commit.assert_not_awaited()

    assert await retraining.spend(session, discord_id=11, days=2, interaction_id=43) is project
    assert (project.status, project.days_spent, character.downtime) == ("completed", 7, 6)
    assert session.add.call_args.args[0].amount == -2
    assert await retraining.spend(session, discord_id=11, days=2, interaction_id=43) is None
    session.commit.assert_awaited_once()
