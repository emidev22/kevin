"""Mission announcements and persistent roster controls."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from src.application import ledger, missions
from src.application.campaign_access import can_review, is_campaign_guild
from src.config import settings
from src.database import async_session_maker
from src.models.cohort import Cohort
from src.models.cycle import Cycle, CycleStatus
from src.models.mission import Mission
from src.services.cohort_service import CohortService
from src.utils import log
from src.views.discord.permissions import campaign_guild, permission, roles

if TYPE_CHECKING:
    from uuid import UUID


def announcement(mission: Mission, cycle: Cycle, cohort: Cohort, roster: list[int]) -> str:
    """Show the current roster and the original cycle."""
    title = discord.utils.escape_markdown(mission.title)
    group = discord.utils.escape_markdown(cohort.name)
    status = "Cancelled" if mission.cancelled else "Signups closed" if cycle.status != CycleStatus.ACTIVE else "Open"
    players = ", ".join(f"<@{member}>" for member in roster) or "No players yet"
    return (
        f"**{title}** · Cycle {cycle.number} · {status}\n"
        f"GM <@{mission.gm_discord_id}> · {group}\n{mission.hook}\n"
        f"**Players {len(roster)}/{mission.capacity}** · {players}"
    )


_refresh_lock = asyncio.Lock()


async def publish_announcement(channel: discord.TextChannel, mission_id: UUID) -> discord.Message | None:
    """Read a roster snapshot, then publish outside the database transaction."""
    async with async_session_maker() as session:
        mission = await session.get(Mission, mission_id)
        if mission is None:
            raise missions.MissionError("Mission not found.")
        cycle = await session.get(Cycle, mission.cycle_id)
        cohort = await session.get(Cohort, mission.cohort_id)
        assert cycle is not None and cohort is not None
        content = announcement(mission, cycle, cohort, await missions.roster(session, mission.id))
        view = SignupView() if not mission.cancelled and cycle.status == CycleStatus.ACTIVE else None
        message_id = mission.announcement_id
    mentions = discord.AllowedMentions.none()
    if message_id is not None:
        message = await channel.fetch_message(message_id)
        await message.edit(content=content, view=view, allowed_mentions=mentions)
        return message
    if view is None:
        return None
    message = await channel.send(content, view=view, allowed_mentions=mentions)
    async with async_session_maker() as session:
        saved = await session.get(Mission, mission_id)
        assert saved is not None
        saved.announcement_id = message.id
        await session.commit()
    return message


async def ensure_discussion(
    channel: discord.TextChannel, mission_id: UUID, message: discord.Message, *, repair: bool
) -> None:
    """Recover the thread and post its ID once, including on legacy threads."""
    async with async_session_maker() as session:
        mission = await session.get(Mission, mission_id)
        if mission is None or mission.cancelled:
            return
        thread_id = mission.thread_id
        title = mission.title[:100]
    if thread_id is not None and not repair:
        return
    thread = message.thread
    if thread is None:
        try:
            existing = await channel.guild.fetch_channel(thread_id or message.id)
        except discord.NotFound:
            if thread_id is not None:
                raise missions.MissionError("The saved discussion thread is missing.") from None
            thread = await message.create_thread(name=title)
        else:
            if not isinstance(existing, discord.Thread):
                raise missions.MissionError("The discussion channel is unavailable.")
            thread = existing
    marker = f"Mission ID `{mission_id}`"
    async for post in thread.history(limit=None, oldest_first=True):
        if post.author.id == message.author.id and post.content.startswith(marker):
            break
    else:
        await thread.send(
            f"{marker}\nGMs can use `/mission refresh` here. The assigned GM can use `/mission cancel`.",
            allowed_mentions=discord.AllowedMentions.none(),
        )
    if thread_id is None:
        async with async_session_maker() as session:
            saved = await session.get(Mission, mission_id)
            assert saved is not None
            saved.thread_id = thread.id
            await session.commit()


async def refresh(client: discord.Client, mission_id: UUID, *, repair: bool = False) -> str:
    """Serialize publication and repair within the running bot."""
    channel_id = settings.DISCORD_CYCLE_CHANNEL_ID
    channel = client.get_channel(channel_id) if channel_id else None
    if not isinstance(channel, discord.TextChannel):
        raise missions.MissionError("The cycle announcement channel is unavailable.")
    async with _refresh_lock:
        message = await publish_announcement(channel, mission_id)
        if message is None:
            return "This mission closed before publication."
        await ensure_discussion(channel, mission_id, message, repair=repair)
        return message.jump_url


async def update(client: discord.Client, mission_id: UUID, *, repair: bool = False) -> str:
    """Keep committed signups available for repair after a Discord failure."""
    try:
        return await refresh(client, mission_id, repair=repair)
    except (discord.HTTPException, missions.MissionError) as exc:
        log.warning("Mission {} update failed: {}", mission_id, exc)
        return f"Discord update pending. A GM can use /mission refresh with ID `{mission_id}`."


class SignupView(discord.ui.View):
    """Resolve the mission from the clicked message, including after a restart."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def change(self, interaction: discord.Interaction, action: missions.Action) -> None:
        """Commit the roster before updating the affected announcements."""
        if not is_campaign_guild(interaction.guild_id) or interaction.message is None:
            await interaction.response.send_message("Use the campaign announcement.", ephemeral=True)
            return
        await interaction.response.defer(thinking=True, ephemeral=True)
        try:
            async with async_session_maker() as session:
                target, previous = await missions.signup(session, interaction.message.id, interaction.user.id, action)
        except (missions.MissionError, ledger.LedgerError) as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        result = await update(interaction.client, target)
        if previous:
            result += "\n" + await update(interaction.client, previous)
        await interaction.followup.send(
            f"Roster updated. {result}", ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @discord.ui.button(label="Join", custom_id="mission:join", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Claim an available slot."""
        await self.change(interaction, "join")

    @discord.ui.button(label="Leave", custom_id="mission:leave", style=discord.ButtonStyle.secondary)
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Withdraw from this roster."""
        await self.change(interaction, "leave")

    @discord.ui.button(label="Switch", custom_id="mission:switch", style=discord.ButtonStyle.primary)
    async def switch(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Move a slot from another mission in this cycle."""
        await self.change(interaction, "switch")


class MissionsCog(commands.GroupCog, group_name="mission", group_description="Manage campaign missions"):
    """Publish and maintain GM-run missions."""

    async def cohort_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest campaign cohorts for the mission."""
        if not can_review(interaction.guild_id, roles(interaction.user)):
            return []
        async with async_session_maker() as session:
            names = await CohortService.list_matching_cohort_names(session, current)
        return [app_commands.Choice(name=name, value=name) for name in names if len(name) <= 100]

    @app_commands.command(description="Publish a mission in the current cycle.")
    @permission("gm")
    @campaign_guild()
    @app_commands.autocomplete(cohort=cohort_choices)
    async def publish(
        self,
        interaction: discord.Interaction,
        title: app_commands.Range[str, 1, 80],
        hook: app_commands.Range[str, 1, 800],
        cohort: str,
        capacity: app_commands.Range[int, 1, 25],
        gm: discord.Member | None = None,
    ) -> None:
        """Assign a GM and publish an announcement with a discussion thread."""
        assigned = gm or interaction.user
        if not can_review(interaction.guild_id, roles(assigned)):
            await interaction.response.send_message(
                "Choose a GM from this campaign.", ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID
            )
            return
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        try:
            async with async_session_maker() as session:
                mission = await missions.create(
                    session, title=title, hook=hook, cohort=cohort, capacity=capacity, gm_id=assigned.id
                )
        except missions.MissionError as exc:
            await interaction.followup.send(str(exc))
            return
        result = await update(interaction.client, mission.id)
        await interaction.followup.send(f"Mission ID `{mission.id}` · {result}")

    @app_commands.command(description="Retry a mission announcement or update its roster.")
    @permission("gm")
    @campaign_guild()
    @app_commands.describe(mission_id="Required outside the mission thread")
    async def refresh(self, interaction: discord.Interaction, mission_id: str | None = None) -> None:
        """Repair the Discord presentation from saved state."""
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        try:
            async with async_session_maker() as session:
                target = await missions.resolve_id(session, mission_id, interaction.channel_id)
        except missions.MissionError as exc:
            await interaction.followup.send(str(exc))
            return
        await interaction.followup.send(await update(interaction.client, target, repair=True))

    @app_commands.command(description="Cancel your mission and release its player slots.")
    @permission("gm")
    @campaign_guild()
    @app_commands.describe(mission_id="Required outside the mission thread")
    async def cancel(self, interaction: discord.Interaction, mission_id: str | None = None) -> None:
        """Cancel a mission as its assigned GM."""
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        try:
            async with async_session_maker() as session:
                target = await missions.resolve_id(session, mission_id, interaction.channel_id)
                await missions.cancel(session, target, interaction.user.id)
        except missions.MissionError as exc:
            await interaction.followup.send(str(exc))
            return
        await interaction.followup.send(f"Mission cancelled. {await update(interaction.client, target)}")


async def setup(bot: commands.Bot) -> None:
    """Register mission commands and restart-safe buttons."""
    bot.add_view(SignupView())
    await bot.add_cog(MissionsCog())
