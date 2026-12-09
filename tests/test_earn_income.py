"""Checks for Earn Income payouts and ledger recording."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import earn_income
from src.models.transaction import ResourceType


@pytest.mark.parametrize(
    ("degree", "level", "payout_level", "days_worked", "credits"),
    [
        ("Success", 4, 5, 3, 30),
        ("Critical success", 20, 20, 3, 2700),
        ("Failure", 4, 5, 3, 3),
        ("Critical failure", 4, 4, 1, 0),
    ],
)
def test_payout_and_time_use_the_job_result(monkeypatch, degree, level, payout_level, days_worked, credits):
    monkeypatch.setattr(earn_income, "roll_d20", lambda *args, **kwargs: (10, 20, degree))
    result = earn_income.resolve(earn_income.IncomeTask(level, 19, payout_level), modifier=10, rank=2, days=3)
    assert (result.days_worked, result.credits) == (days_worked, credits)


@pytest.mark.asyncio
async def test_work_records_both_resources_and_replay_never_rolls_again(monkeypatch):
    character = SimpleNamespace(id=uuid4(), level=4, downtime=5, credits=2)
    skill = SimpleNamespace(rank=2, modifier=10, label="Crafting", lore=False)
    export = SimpleNamespace(statistics=SimpleNamespace(skills={"crafting": skill}))
    session = MagicMock()
    lookup = MagicMock()
    lookup.first.side_effect = [None, uuid4()]
    session.exec = AsyncMock(return_value=lookup)
    session.commit = AsyncMock()
    monkeypatch.setattr(earn_income.ledger, "authorize", MagicMock())
    monkeypatch.setattr(earn_income, "lock_member", AsyncMock())
    monkeypatch.setattr(earn_income.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(earn_income, "cached_statistics", lambda _: export)
    roll = MagicMock(return_value=(10, 20, "Success"))
    monkeypatch.setattr(earn_income, "roll_d20", roll)

    params = {"discord_id": 11, "guild_id": 22, "interaction_id": 33, "skill_key": "crafting", "days": 3}
    _, result = await earn_income.work(session, **params)
    assert result.credits == 24
    assert (character.downtime, character.credits) == (2, 26)
    entries = [call.args[0] for call in session.add.call_args_list]
    assert [(entry.resource, entry.amount) for entry in entries] == [
        (ResourceType.DOWNTIME, -3),
        (ResourceType.CREDITS, 24),
    ]
    assert await earn_income.work(session, **params) is None
    roll.assert_called_once()
    session.commit.assert_awaited_once()
