"""Exercise roster changes and capacity checks."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import missions
from src.models.cycle import Cycle, CycleStatus
from src.models.mission import Mission, MissionSlot


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action,full,wrong_group,allowed",
    [
        ("join", False, False, False),
        ("switch", True, False, False),
        ("switch", False, True, False),
        ("switch", False, False, True),
    ],
)
async def test_switch_preserves_existing_slot_until_eligible(monkeypatch, action, full, wrong_group, allowed):
    cycle = Cycle(number=1, status=CycleStatus.ACTIVE)
    target = Mission(cycle_id=cycle.id, cohort_id=uuid4(), gm_discord_id=7, capacity=1, title="Test", hook="Go")
    slot = MissionSlot(cycle_id=cycle.id, player_id=uuid4(), mission_id=uuid4())
    previous = slot.mission_id
    session = MagicMock(get=AsyncMock(return_value=cycle), commit=AsyncMock())
    session.exec = AsyncMock(side_effect=[SimpleNamespace(first=lambda: target), SimpleNamespace(first=lambda: slot)])
    monkeypatch.setattr(missions.cycles, "lock_cycle_changes", AsyncMock())
    monkeypatch.setattr(
        missions.PlayerService, "get_by_discord_id", AsyncMock(return_value=SimpleNamespace(id=slot.player_id))
    )
    character = SimpleNamespace(cohort_id=uuid4() if wrong_group else target.cohort_id)
    monkeypatch.setattr(missions.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(missions, "roster", AsyncMock(return_value=[8] if full else []))
    if allowed:
        assert await missions.signup(session, 1, 7, action) == (target.id, previous)
        assert slot.mission_id == target.id
        session.commit.assert_awaited_once()
    else:
        with pytest.raises(missions.MissionError):
            await missions.signup(session, 1, 7, action)
        assert slot.mission_id == previous
        session.commit.assert_not_awaited()
