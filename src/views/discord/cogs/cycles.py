"""Campaign cycle commands and participation interest."""

from datetime import date

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import func
from sqlmodel import select, text

from src.application import cycles, onboarding
from src.config import settings
from src.database import async_session_maker
from src.models.cohort import Cohort
from src.models.cycle import Cycle, CycleInterest
from src.models.player import Player
from src.views.discord.cogs.registration import roles


def cycle_text(cycle: Cycle) -> str:
    """Describe a cycle for its announcement or status response."""
    title = discord.utils.escape_mentions(discord.utils.escape_markdown(cycle.title or "Untitled"))
    result = f"**Cycle {cycle.number}: {title}**\nDates: {cycle.start_date} through {cycle.end_date}"
    if cycle.coordinator_notes:
        result += f"\nDirective: {discord.utils.escape_mentions(cycle.coordinator_notes)}"
    if cycle.rules:
        result += f"\nRules: {discord.utils.escape_mentions(cycle.rules)}"
    return result


class InterestView(discord.ui.View):
    """Persistent button associated with the current cycle announcement."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Toggle participation interest", style=discord.ButtonStyle.primary, custom_id="cycle:interest"
    )
    async def interest(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        """Toggle the registered player's interest in this cycle."""
        del button
        if interaction.guild_id != settings.DISCORD_GUILD_ID or interaction.message is None:
            await interaction.response.send_message("Use the cycle announcement in the campaign server.")
            return
        await interaction.response.defer()
        async with async_session_maker() as session:
            await session.exec(text("SELECT pg_advisory_xact_lock(71492411)"))
            cycle = await cycles.current(session)
            player = (await session.exec(select(Player).where(Player.discord_id == interaction.user.id))).first()
            if cycle is None or cycle.announcement_id != interaction.message.id:
                message = "This cycle is no longer open."
            elif player is None:
                message = "Register as a player before expressing interest."
            else:
                await session.exec(text("SELECT pg_advisory_xact_lock(:key)"), params={"key": interaction.user.id})
                entry = (
                    await session.exec(
                        select(CycleInterest).where(
                            CycleInterest.cycle_id == cycle.id, CycleInterest.player_id == player.id
                        )
                    )
                ).first()
                if entry:
                    await session.delete(entry)
                    message = "Your participation interest was removed."
                else:
                    session.add(CycleInterest(cycle_id=cycle.id, player_id=player.id))
                    message = "Your participation interest was recorded."
                await session.commit()
        await interaction.followup.send(message)


class CyclesCog(commands.GroupCog, group_name="cycle", group_description="Manage campaign cycles"):
    """Open, view, and close cycles."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        bot.add_view(InterestView())

    async def publish(self, cycle: Cycle) -> str:
        """Publish an announcement and save its message ID."""
        channel_id = settings.DISCORD_CYCLE_CHANNEL_ID
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                channel = None
        if not isinstance(channel, discord.TextChannel) or channel.guild.id != settings.DISCORD_GUILD_ID:
            return "Announcement pending: configure a campaign cycle announcement channel."
        role_id = settings.DISCORD_CYCLE_NOTIFY_ROLE_ID
        role = channel.guild.get_role(role_id) if role_id else None
        if role is None or role.is_default():
            return "Announcement pending: configure the cycle notification role."
        bot_member = channel.guild.me
        if not role.mentionable and (bot_member is None or not channel.permissions_for(bot_member).mention_everyone):
            return "Announcement pending: Kevin cannot mention the configured role."
        try:
            message = await channel.send(
                f"{role.mention}\n{cycle_text(cycle)}",
                view=InterestView(),
                allowed_mentions=discord.AllowedMentions(roles=[role], users=False, everyone=False),
            )
        except discord.HTTPException:
            return "Announcement pending: Kevin could not post to the configured channel."
        async with async_session_maker() as session:
            stored = await session.get(Cycle, cycle.id)
            if stored is not None:
                stored.announcement_id = message.id
                session.add(stored)
                await session.commit()
        return f"Announcement: {message.jump_url}"

    @app_commands.command(name="open", description="Open a campaign cycle (GM only).")
    async def open(
        self,
        interaction: discord.Interaction,
        name: app_commands.Range[str, 1, 80],
        start: str,
        end: str,
        directive: app_commands.Range[str, 1, 800] | None = None,
        rules: app_commands.Range[str, 1, 800] | None = None,
    ) -> None:
        """Open a cycle with inclusive ISO dates."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        try:
            start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
        except ValueError:
            await interaction.response.send_message("Enter dates as YYYY-MM-DD.")
            return
        await interaction.response.defer()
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
    async def status(self, interaction: discord.Interaction) -> None:
        """Show current cycle information."""
        if interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        async with async_session_maker() as session:
            cycle = await cycles.current(session)
            count = (
                (
                    await session.exec(select(func.count(CycleInterest.id)).where(CycleInterest.cycle_id == cycle.id))
                ).one()
                if cycle
                else 0
            )
            cohort_counts = (
                (
                    await session.exec(
                        select(Cohort.name, func.count(CycleInterest.id))
                        .join(Player, Player.cohort_id == Cohort.id)
                        .join(CycleInterest, CycleInterest.player_id == Player.id)
                        .where(CycleInterest.cycle_id == cycle.id)
                        .group_by(Cohort.name)
                        .order_by(Cohort.name)
                    )
                ).all()
                if cycle
                else []
            )
        result = f"{cycle_text(cycle)}\nInterested players: {count}" if cycle else "No cycle is open."
        if cohort_counts:
            result += "\n" + "\n".join(
                f"{discord.utils.escape_markdown(name)}: {number}" for name, number in cohort_counts
            )
        await interaction.response.send_message(result)

    @app_commands.command(name="publish", description="Retry a missing cycle announcement (GM only).")
    async def publish_command(self, interaction: discord.Interaction) -> None:
        """Retry publication when opening could not post an announcement."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        await interaction.response.defer()
        async with async_session_maker() as session:
            cycle = await cycles.current(session)
        if cycle is None:
            await interaction.followup.send("There is no open cycle.")
        elif cycle.announcement_id is not None:
            await interaction.followup.send("The current cycle already has an announcement.")
        else:
            await interaction.followup.send(await self.publish(cycle))

    @app_commands.command(name="close", description="Close the current cycle (GM only).")
    async def close(self, interaction: discord.Interaction) -> None:
        """Close the current cycle while preserving its history."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        async with async_session_maker() as session:
            try:
                cycle = await cycles.close_cycle(session)
            except cycles.CycleError as exc:
                await interaction.response.send_message(str(exc))
                return
        await interaction.response.send_message(f"Cycle {cycle.number} closed.")

    @app_commands.command(name="extend", description="Extend the current cycle deadline (GM only).")
    async def extend(self, interaction: discord.Interaction, end: str) -> None:
        """Extend a cycle's deadline and update its announcement."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        try:
            end_date = date.fromisoformat(end)
        except ValueError:
            await interaction.response.send_message("Enter the date as YYYY-MM-DD.")
            return
        await interaction.response.defer()
        async with async_session_maker() as session:
            try:
                cycle = await cycles.extend_cycle(session, end_date)
            except cycles.CycleError as exc:
                await interaction.followup.send(str(exc))
                return
        result = f"Cycle {cycle.number} now ends on {end_date}."
        channel = self.bot.get_channel(settings.DISCORD_CYCLE_CHANNEL_ID) if settings.DISCORD_CYCLE_CHANNEL_ID else None
        if cycle.announcement_id and isinstance(channel, discord.TextChannel):
            try:
                announcement = await channel.fetch_message(cycle.announcement_id)
                role_id = settings.DISCORD_CYCLE_NOTIFY_ROLE_ID
                prefix = f"<@&{role_id}>\n" if role_id else ""
                await announcement.edit(
                    content=prefix + cycle_text(cycle), allowed_mentions=discord.AllowedMentions.none()
                )
            except discord.HTTPException:
                result += " The announcement could not be updated."
        await interaction.followup.send(result)


async def setup(bot: commands.Bot) -> None:
    """Register cycle commands."""
    await bot.add_cog(CyclesCog(bot))
