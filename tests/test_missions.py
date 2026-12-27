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


@pytest.mark.asyncio
async def test_mission_id_from_thread_or_explicit_argument():
    target = uuid4()
    session = MagicMock()
    session.exec = AsyncMock(return_value=SimpleNamespace(one_or_none=lambda: target))
    assert await missions.resolve_id(session, None, 123) == target
    explicit = uuid4()
    assert await missions.resolve_id(session, str(explicit), 123) == explicit
    session.exec.assert_awaited_once()
    with pytest.raises(missions.MissionError, match="mission thread"):
        await missions.resolve_id(session, None, None)
    with pytest.raises(missions.MissionError, match="valid mission ID"):
        await missions.resolve_id(session, "bad", 123)


@pytest.mark.asyncio
async def test_signup_confirmation_is_ephemeral(monkeypatch):
    from src.views.discord.cogs import missions as cog

    monkeypatch.setattr(cog.settings, "DISCORD_GUILD_ID", 100)
    session = MagicMock()
    session.__aenter__ = AsyncMock()
    session.__aexit__ = AsyncMock()
    monkeypatch.setattr(cog, "async_session_maker", lambda: session)
    monkeypatch.setattr(missions, "signup", AsyncMock(return_value=(uuid4(), None)))
    monkeypatch.setattr(cog, "update", AsyncMock(return_value="link"))
    interaction = MagicMock(guild_id=100)
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    await cog.SignupView().change(interaction, "join")
    interaction.response.defer.assert_awaited_once_with(thinking=True, ephemeral=True)
    assert interaction.followup.send.await_args.kwargs["ephemeral"]
