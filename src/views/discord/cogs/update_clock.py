"""Run Kevin's shared update cycle for durable background work."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from typing import TYPE_CHECKING

from discord.ext import commands

from src.application import character_lifecycle, inventory_delivery, onboarding, payments
from src.config import settings
from src.database import async_session_maker
from src.integrations.foundry import FoundryClient
from src.utils import log
from src.views.discord.character_ledgers import (
    due_character_ledgers,
    due_inventory_receipts,
    rename_linked_ledgers,
    retry_character_ledger,
    try_publish_inventory_receipt,
)
from src.views.discord.cogs.registration import notify_foundry_ready

if TYPE_CHECKING:
    import discord

UPDATE_INTERVAL = 90


class GlobalUpdateClockCog(commands.Cog):
    """Refresh outstanding work and retry failures on the same clock."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.work_added = asyncio.Event()
        self.clock_task: asyncio.Task[None] | None = None

    async def cog_load(self) -> None:
        """Start the worker when at least one integration is configured."""
        if settings.FOUNDRY_MIDDLEWARE_URL or settings.DISCORD_LEDGER_FORUM_ID:
            self.clock_task = asyncio.create_task(self.run_clock())

    async def cog_unload(self) -> None:
        """Cancel the worker during bot shutdown or extension unload."""
        if self.clock_task is not None:
            self.clock_task.cancel()
            with suppress(asyncio.CancelledError):
                await self.clock_task

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Remove UUID suffixes from existing ledger titles after startup."""
        guild = self.campaign_guild()
        if guild is not None:
            await rename_linked_ledgers(guild)

    @commands.Cog.listener()
    async def on_campaign_work_added(self) -> None:
        """Wake the paused clock after a request has been committed."""
        self.work_added.set()

    @commands.Cog.listener()
    async def on_guild_available(self, guild: discord.Guild) -> None:
        """Recheck stored work when the configured Discord guild returns."""
        if guild.id == settings.DISCORD_GUILD_ID:
            self.work_added.set()

    async def run_clock(self) -> None:
        """Wait without polling while the durable work queues are empty."""
        await self.bot.wait_until_ready()
        next_tick = None
        while True:
            # Clear before querying so a concurrent commit cannot lose its wakeup.
            self.work_added.clear()
            try:
                if not await self.has_pending_work():
                    next_tick = None
                    await self.work_added.wait()
                    continue
            except Exception as exc:
                log.warning("Background update could not check pending work ({})", type(exc).__name__)
            if next_tick is None:
                next_tick = monotonic() + UPDATE_INTERVAL
            await asyncio.sleep(max(0, next_tick - monotonic()))
            next_tick = monotonic() + UPDATE_INTERVAL
            await self.update()

    def campaign_guild(self) -> discord.Guild | None:
        """Return the configured campaign guild when Discord has it available."""
        guild_id = settings.DISCORD_GUILD_ID
        return self.bot.get_guild(guild_id) if guild_id else None

    async def has_pending_work(self) -> bool:
        """Find work awaiting execution, status, or receipt publication."""
        before = datetime.now(UTC)
        async with async_session_maker() as session:
            if await payments.payable(session):
                return True
        if settings.FOUNDRY_MIDDLEWARE_URL:
            async with async_session_maker() as session:
                if await inventory_delivery.due_deliveries(session, before):
                    return True
                if await character_lifecycle.due_folder_moves(session, before):
                    return True
                if settings.FOUNDRY_ACCESS_URL and await onboarding.due_player_setups(session, before):
                    return True
        return bool(
            settings.DISCORD_LEDGER_FORUM_ID
            and self.campaign_guild()
            and (await due_inventory_receipts(before) or await due_character_ledgers(before))
        )

    async def update(self) -> None:
        """Process bounded batches based on the records Kevin already tracks."""
        before = datetime.now(UTC)
        guild = self.campaign_guild()
        jobs = [self.retry_payments()]
        if settings.FOUNDRY_MIDDLEWARE_URL:
            jobs.append(self.update_inventory(guild, before))
            jobs.append(self.retry_folder_moves(before))
        if settings.FOUNDRY_MIDDLEWARE_URL and settings.FOUNDRY_ACCESS_URL:
            jobs.append(self.retry_provisioning(guild, before))
        if guild is not None and self.bot.user is not None and settings.DISCORD_LEDGER_FORUM_ID:
            jobs.append(self.retry_inventory_receipts(guild, self.bot.user.id, before))
            jobs.append(self.retry_ledger(guild, self.bot.user.id, before))
        for result in await asyncio.gather(*jobs, return_exceptions=True):
            if isinstance(result, Exception):
                log.warning("Global Update Clock task could not finish ({})", type(result).__name__)

    async def retry_payments(self) -> None:
        """Settle eligible proceeds and refunds independently."""
        async with async_session_maker() as session:
            ids = await payments.payable(session)
        for payment_id in ids:
            try:
                async with async_session_maker() as session:
                    await payments.apply(session, payment_id)
            except Exception:
                log.exception("Could not apply pending payment {}", payment_id)

    async def retry_provisioning(self, guild: discord.Guild | None, before: datetime) -> None:
        """Recover approved Foundry player setup by its reservation IDs."""
        async with async_session_maker() as session:
            registration_ids = await onboarding.due_player_setups(session, before)
        for registration_id in registration_ids:
            try:
                async with async_session_maker() as session:
                    completed = await onboarding.retry_player_setup(session, registration_id, before)
                if completed is not None and guild is not None:
                    member = guild.get_member(completed.discord_id) or await guild.fetch_member(completed.discord_id)
                    if not await notify_foundry_ready(member):
                        log.warning("Foundry access DM could not be sent for Discord member {}", member.id)
            except Exception as exc:
                log.warning("Foundry retry {} could not finish ({})", registration_id, type(exc).__name__)

    async def update_inventory(self, guild: discord.Guild | None, before: datetime) -> None:
        """Check only unfinished inventory deliveries tracked in Kevin."""
        async with async_session_maker() as session:
            delivery_ids = await inventory_delivery.due_deliveries(session, before)
        if not delivery_ids or not settings.FOUNDRY_MIDDLEWARE_URL:
            return
        async with FoundryClient(
            settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
        ) as client:
            for delivery_id in delivery_ids:
                try:
                    async with async_session_maker() as session:
                        delivery = await inventory_delivery.reconcile(
                            session, delivery_id, client.inventory, checked_before=before
                        )
                    if (
                        guild is not None
                        and self.bot.user is not None
                        and delivery is not None
                        and delivery.status in inventory_delivery.TERMINAL_STATUSES
                    ):
                        await try_publish_inventory_receipt(guild, self.bot.user.id, delivery_id)
                except Exception as exc:
                    log.warning("Inventory update {} could not finish ({})", delivery_id, type(exc).__name__)

    async def retry_folder_moves(self, before: datetime) -> None:
        """Retry queued moves to or from a player's Retired folder."""
        async with async_session_maker() as session:
            pending = await character_lifecycle.due_folder_moves(session, before)
        for character_id, discord_id in pending:
            try:
                async with async_session_maker() as session:
                    await character_lifecycle.move_actor(session, character_id, discord_id, before=before)
            except Exception as exc:
                log.warning("Foundry folder move for character {} deferred ({})", character_id, type(exc).__name__)

    async def retry_inventory_receipts(self, guild: discord.Guild, bot_id: int, before: datetime) -> None:
        """Recover pending Discord receipt publication independently of Foundry."""
        for delivery_id in await due_inventory_receipts(before):
            await try_publish_inventory_receipt(guild, bot_id, delivery_id)

    async def retry_ledger(self, guild: discord.Guild, bot_id: int, before: datetime) -> None:
        """Recover missing ledger posts and resource receipts."""
        for character_id, owner_id in await due_character_ledgers(before):
            try:
                await retry_character_ledger(guild, bot_id, character_id, owner_id, before)
            except Exception as exc:
                log.warning("Resource ledger retry for character {} deferred ({})", character_id, type(exc).__name__)


async def setup(bot: commands.Bot) -> None:
    """Install the background update cycle without adding Discord commands."""
    await bot.add_cog(GlobalUpdateClockCog(bot))
