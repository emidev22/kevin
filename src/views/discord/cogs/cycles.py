"""Campaign cycle commands and participation interest."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import func
from sqlmodel import col, select

from src.application import cycles
from src.application.campaign_access import is_campaign_guild
from src.application.missions import MissionError
from src.config import settings
from src.database import async_session_maker
from src.models.cycle import Cycle, CycleInterest, CycleStatus
from src.models.mission import Mission
from src.utils import log
from src.views.discord.cogs import missions
from src.views.discord.permissions import campaign_guild, permission

_announcement_lock = asyncio.Lock()


def cycle_text(cycle: Cycle, cohort_counts: list[tuple[str, int]] | None = None) -> str:
    """Describe a cycle for its announcement or status response."""
    title = discord.utils.escape_mentions(discord.utils.escape_markdown(cycle.title or "Untitled"))

    def timestamp(value: date | None, *, end: bool = False) -> str:
        if value is None:
            return "Not set"
        instant = datetime(
            value.year,
            value.month,
            value.day,
            23 if end else 0,
            59 if end else 0,
            tzinfo=ZoneInfo(settings.CYCLE_TIMEZONE),
        )
        seconds = int(instant.timestamp())
        return f"<t:{seconds}:D> (<t:{seconds}:R>)"

    result = (
        f"**Cycle {cycle.number}: {title}**\nStarts: {timestamp(cycle.start_date)}"
        f"\nEnds: {timestamp(cycle.end_date, end=True)}"
    )
    if cycle.status == CycleStatus.COMPLETED:
        result += "\n**Closed**"
    if cycle.coordinator_notes:
        result += f"\nDirective: {discord.utils.escape_mentions(cycle.coordinator_notes)}"
    if cycle.rules:
        result += f"\nRules: {discord.utils.escape_mentions(cycle.rules)}"
    if cohort_counts is not None:
        lines = [
            f"{discord.utils.escape_mentions(discord.utils.escape_markdown(name))}: {count}"
            for name, count in cohort_counts
        ]
        result += "\n\n**Participation interest**\n" + ("\n".join(lines) or "No cohorts yet.")
    return result


async def refresh_announcement(message: discord.Message) -> bool:
    """Update the existing announcement with the latest committed counts."""
    async with _announcement_lock:
        async with async_session_maker() as session:
            cycle = (await session.exec(select(Cycle).where(Cycle.announcement_id == message.id))).first()
            if cycle is None:
                return False
            counts = await cycles.interest_counts(session, cycle.id)
            role_id = settings.DISCORD_CYCLE_NOTIFY_ROLE_ID
            prefix = f"<@&{role_id}>\n" if role_id else ""
            content = prefix + cycle_text(cycle, counts)
        try:
            if cycle.status == CycleStatus.COMPLETED:
                await message.edit(content=content, allowed_mentions=discord.AllowedMentions.none(), view=None)
            else:
                await message.edit(content=content, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            log.warning("Could not refresh cycle announcement {}: {}", message.id, exc)
            return False
        return True


async def refresh_cycle_announcement(bot: commands.Bot, cycle: Cycle) -> bool:
    """Refresh a posted announcement; unannounced cycles need no refresh."""
    if cycle.announcement_id is None:
        return True
    channel_id = settings.DISCORD_CYCLE_CHANNEL_ID
    channel = bot.get_channel(channel_id) if channel_id else None
    if not isinstance(channel, discord.TextChannel):
        log.warning("Cannot find the configured cycle announcement channel")
        return False
    try:
        announcement = await channel.fetch_message(cycle.announcement_id)
    except discord.HTTPException as exc:
        log.warning("Could not fetch cycle announcement {}: {}", cycle.announcement_id, exc)
        return False
    return await refresh_announcement(announcement)


class InterestView(discord.ui.View):
    """Persistent button associated with the current cycle announcement."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Toggle participation interest", style=discord.ButtonStyle.primary, custom_id="cycle:interest"
    )
    async def interest(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Toggle the registered player's interest in this cycle."""
        del button
        if not is_campaign_guild(interaction.guild_id) or interaction.message is None:
            await interaction.response.send_message(
                "Use the cycle announcement in the campaign server.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        async with async_session_maker() as session:
            try:
                message = await cycles.toggle_interest(
                    session, message_id=interaction.message.id, discord_id=interaction.user.id
                )
            except cycles.CycleError as exc:
                await interaction.followup.send(str(exc), ephemeral=True)
                return
        if not await refresh_announcement(interaction.message):
            message += " The announcement could not be refreshed."
        await interaction.followup.send(message, ephemeral=True)


class CyclesCog(commands.GroupCog, group_name="cycle", group_description="Manage campaign cycles"):
    """Open, view, and close cycles."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        bot.add_view(InterestView())

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Refresh the latest cycle announcement after startup or reconnect."""
        async with async_session_maker() as session:
            cycle = (
                await session.exec(
                    select(Cycle).where(col(Cycle.announcement_id).is_not(None)).order_by(col(Cycle.number).desc())
                )
            ).first()
        if cycle is not None:
            await refresh_cycle_announcement(self.bot, cycle)

    async def publish(self, cycle: Cycle) -> str:
        """Publish an announcement and save its message ID."""
        channel_id = settings.DISCORD_CYCLE_CHANNEL_ID
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                channel = None
        if not isinstance(channel, discord.TextChannel) or not is_campaign_guild(channel.guild.id):
            return "Announcement pending: configure a campaign cycle announcement channel."
        role_id = settings.DISCORD_CYCLE_NOTIFY_ROLE_ID
        role = channel.guild.get_role(role_id) if role_id else None
        if role is None or role.is_default():
            return "Announcement pending: configure the cycle notification role."
        bot_member = channel.guild.me
        if not role.mentionable and (bot_member is None or not channel.permissions_for(bot_member).mention_everyone):
            return "Announcement pending: Kevin cannot mention the configured role."
        async with async_session_maker() as session:
            await cycles.lock_cycle_changes(session)
            stored = await session.get(Cycle, cycle.id)
            if stored is None or stored.status == CycleStatus.COMPLETED:
                return "This cycle is no longer open."
            if stored.announcement_id is not None:
                return "The current cycle already has an announcement."
            counts = await cycles.interest_counts(session, stored.id)
            try:
                message = await channel.send(
                    f"{role.mention}\n{cycle_text(stored, counts)}",
                    view=InterestView(),
                    allowed_mentions=discord.AllowedMentions(roles=[role], users=False, everyone=False),
                )
            except discord.HTTPException as exc:
                log.warning("Could not publish cycle {} announcement: {}", stored.number, exc)
                return "Announcement pending: Kevin could not post to the configured channel."
            stored.announcement_id = message.id
            session.add(stored)
            await session.commit()
        return f"Announcement: {message.jump_url}"

    @app_commands.command(name="open", description="Open a campaign cycle (GM only).")
    @permission("gm")
    @campaign_guild()
    @app_commands.describe(start="Start date: dd-mm or dd-mm-yyyy", end="End date: dd-mm or dd-mm-yyyy")
    async def open(
        self,
        interaction: discord.Interaction,
        name: app_commands.Range[str, 1, 80],
        start: str,
        end: str,
        directive: app_commands.Range[str, 1, 800] | None = None,
        rules: app_commands.Range[str, 1, 800] | None = None,
    ) -> None:
        """Open a cycle using inclusive dates."""
        try:
            start_date = cycles.parse_date(start, timezone=settings.CYCLE_TIMEZONE)
            end_date = cycles.parse_date(end, timezone=settings.CYCLE_TIMEZONE)
        except ValueError as exc:
            await interaction.response.send_message(
                str(exc), ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID
            )
            return
        if end_date < start_date:
            await interaction.response.send_message(
                "The end date must be on or after the start date.",
                ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID,
            )
            return
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        try:
            async with async_session_maker() as session:
                cycle = await cycles.open_cycle(
                    session, title=name, start=start_date, end=end_date, directive=directive, rules=rules
                )
        except cycles.CycleError as exc:
            await interaction.followup.send(str(exc))
            return
        result = await self.publish(cycle)
        await interaction.followup.send(f"Cycle {cycle.number} opened. {result}")

    @app_commands.command(name="status", description="Show the current campaign cycle and interest count.")
    @permission("any")
    @campaign_guild()
    async def status(self, interaction: discord.Interaction) -> None:
        """Show current cycle information."""
        async with async_session_maker() as session:
            cycle = await cycles.current(session)
            count = (
                (
                    await session.exec(
                        select(func.count(col(CycleInterest.id))).where(CycleInterest.cycle_id == cycle.id)
                    )
                ).one()
                if cycle
                else 0
            )
            cohort_counts = await cycles.interest_counts(session, cycle.id) if cycle else []
        result = f"{cycle_text(cycle)}\nInterested players: {count}" if cycle else "No cycle is open."
        if cohort_counts:
            result += "\n" + "\n".join(
                f"{discord.utils.escape_markdown(name)}: {number}" for name, number in cohort_counts
            )
        await interaction.response.send_message(
            result, ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID
        )

    @app_commands.command(name="publish", description="Retry a missing cycle announcement (GM only).")
    @permission("gm")
    @campaign_guild()
    async def publish_command(self, interaction: discord.Interaction) -> None:
        """Retry publication when opening could not post an announcement."""
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        async with async_session_maker() as session:
            cycle = await cycles.current(session)
        if cycle is None:
            await interaction.followup.send("There is no open cycle.")
        elif cycle.announcement_id is not None:
            await interaction.followup.send("The current cycle already has an announcement.")
        else:
            await interaction.followup.send(await self.publish(cycle))

    @app_commands.command(name="close", description="Close the current cycle (GM only).")
    @permission("gm")
    @campaign_guild()
    async def close(self, interaction: discord.Interaction) -> None:
        """Close the current cycle while preserving its history."""
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        async with async_session_maker() as session:
            try:
                cycle = await cycles.close_cycle(session)
            except cycles.CycleError as exc:
                await interaction.followup.send(str(exc))
                return
        result = f"Cycle {cycle.number} closed."
        if not await refresh_cycle_announcement(self.bot, cycle):
            result += " The announcement could not be updated."
        async with async_session_maker() as session:
            ids = (await session.exec(select(Mission.id).where(Mission.cycle_id == cycle.id))).all()
        for mission_id in ids:
            try:
                await missions.refresh(self.bot, mission_id)
            except discord.HTTPException, MissionError:
                result += f" Use /mission refresh for `{mission_id}`."
        await interaction.followup.send(result)

    @app_commands.command(name="extend", description="Extend the current cycle deadline (GM only).")
    @permission("gm")
    @campaign_guild()
    @app_commands.describe(end="New end date: dd-mm or dd-mm-yyyy")
    async def extend(self, interaction: discord.Interaction, end: str) -> None:
        """Extend a cycle's deadline and update its announcement."""
        try:
            end_date = cycles.parse_date(end, timezone=settings.CYCLE_TIMEZONE)
        except ValueError as exc:
            await interaction.response.send_message(
                str(exc), ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID
            )
            return
        await interaction.response.defer(ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID)
        async with async_session_maker() as session:
            try:
                cycle = await cycles.extend_cycle(session, end_date)
            except cycles.CycleError as exc:
                await interaction.followup.send(str(exc))
                return
        result = f"Cycle {cycle.number} now ends on {end_date}."
        if not await refresh_cycle_announcement(self.bot, cycle):
            result += " The announcement could not be updated."
        await interaction.followup.send(result)


async def setup(bot: commands.Bot) -> None:
    """Register cycle commands."""
    await bot.add_cog(CyclesCog(bot))
