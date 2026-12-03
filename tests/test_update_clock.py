import asyncio
from contextlib import suppress
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.views.discord.cogs import update_clock


@pytest.mark.asyncio
async def test_shared_clock_pauses_and_wakes_for_waiting_work(monkeypatch):
    bot = MagicMock()
    bot.wait_until_ready = AsyncMock()
    cog = update_clock.GlobalUpdateClockCog(bot)
    first_check, idle_again = asyncio.Event(), asyncio.Event()
    countdown, finish_countdown = asyncio.Event(), asyncio.Event()
    checked = 0

    async def has_work():
        nonlocal checked
        checked += 1
        if checked == 1:
            first_check.set()
        if checked == 3:
            idle_again.set()
        return checked == 2

    async def sleep(delay):
        assert 89 < delay <= 90
        countdown.set()
        await finish_countdown.wait()

    monkeypatch.setattr(cog, "has_pending_work", has_work)
    monkeypatch.setattr(cog, "update", AsyncMock())
    monkeypatch.setattr(update_clock, "asyncio", SimpleNamespace(sleep=sleep))

    task = asyncio.create_task(cog.run_clock())
    try:
        async with asyncio.timeout(2):
            await first_check.wait()
            assert not countdown.is_set()
            await cog.on_campaign_work_added()
            await countdown.wait()
            cog.update.assert_not_awaited()
            finish_countdown.set()
            await idle_again.wait()
            cog.update.assert_awaited_once()
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
