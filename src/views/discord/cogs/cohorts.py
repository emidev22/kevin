"""Cohort-related Discord commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from src.application.campaign_access import can_review
from src.database import async_session_maker
from src.models.cohort import MAX_LEVEL, MIN_LEVEL
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService
from src.views.discord.autocomplete import autocomplete_from
from src.views.discord.permissions import roles

cohort_autocomplete = autocomplete_from(CohortService.list_matching_cohort_names)


class CohortCog(commands.Cog):
    """Commands for viewing campaign cohorts."""

    cohort = app_commands.Group(name="cohort", description="View and manage campaign cohorts")

    async def require_gm(self, interaction: discord.Interaction) -> bool:
        """Require a current GM role in the configured campaign guild."""
        if not can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return False
        return True

    @cohort.command(name="assign", description="Assign a player and their characters to a cohort.")
    @app_commands.autocomplete(cohort_name=cohort_autocomplete)  # pyright: ignore[reportArgumentType]
    async def assign(self, interaction: discord.Interaction, member: discord.Member, cohort_name: str) -> None:
        """Assign the player and their characters to a cohort."""
        if not await self.require_gm(interaction):
            return
        async with async_session_maker() as session:
            player = await PlayerService.get_by_discord_id(session, member.id)
            cohort = await CohortService.get_cohort_by_name(session, cohort_name)
            if player is None or cohort is None:
                await interaction.response.send_message("Player or cohort was not found.")
                return
            await CohortService.assign_player(session, player, cohort)
        await interaction.response.send_message(f"{member.mention} and their characters are now in **{cohort.name}**.")

    @cohort.command(name="level", description="View cohort levels or set one as a GM.")
    @app_commands.autocomplete(cohort_name=cohort_autocomplete)  # pyright: ignore[reportArgumentType]
    async def set_level(
        self,
        interaction: discord.Interaction,
        cohort_name: str | None = None,
        level: app_commands.Range[int, MIN_LEVEL, MAX_LEVEL] | None = None,
    ) -> None:
        """Show cohort levels or change one when authorized."""
        if level is not None and not await self.require_gm(interaction):
            return
        async with async_session_maker() as session:
            if cohort_name is None:
                cohorts = await CohortService.list_cohorts(session)
                if level is not None:
                    await interaction.response.send_message("Choose a cohort when setting its level.")
                    return
                result = "\n".join(f"**{item.name}** — Level {item.level}" for item in cohorts)
            else:
                cohort = await CohortService.get_cohort_by_name(session, cohort_name)
                if cohort is None:
                    await interaction.response.send_message("Cohort was not found.")
                    return
                if level is not None:
                    await CohortService.set_level(session, cohort, level)
                    result = f"**{cohort.name}** is now level {level}."
                else:
                    result = f"**{cohort.name}** is level {cohort.level}."
        await interaction.response.send_message(result or "No cohorts have been created yet.")

    @cohort.command(name="create", description="Create a campaign cohort.")
    async def create(
        self,
        interaction: discord.Interaction,
        name: app_commands.Range[str, 1, 80],
        level: app_commands.Range[int, MIN_LEVEL, MAX_LEVEL] = MIN_LEVEL,
    ) -> None:
        """Create a cohort when the invoking member is an administrator."""
        if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("This command requires Discord administrator permission.")
            return
        async with async_session_maker() as session:
            if await CohortService.get_cohort_by_name(session, name):
                await interaction.response.send_message("A cohort with that name already exists.")
                return
            cohort = await CohortService.create_cohort(session, name, level)
        await interaction.response.send_message(f"Created **{cohort.name}** at level {cohort.level}.")

    @cohort.command(name="merge", description="Merge one cohort into another and delete the source cohort.")
    @app_commands.autocomplete(source=cohort_autocomplete, target=cohort_autocomplete)  # pyright: ignore[reportArgumentType]
    async def merge(self, interaction: discord.Interaction, source: str, target: str) -> None:
        """Move a cohort's records to another and remove the source."""
        if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("This command requires Discord administrator permission.")
            return
        if source.casefold() == target.casefold():
            await interaction.response.send_message("Choose two different cohorts.")
            return
        async with async_session_maker() as session:
            source_cohort = await CohortService.get_cohort_by_name(session, source)
            target_cohort = await CohortService.get_cohort_by_name(session, target)
            if source_cohort is None or target_cohort is None:
                await interaction.response.send_message("Source or receiving cohort was not found.")
                return
            await CohortService.merge_cohorts(session, source_cohort, target_cohort)
        await interaction.response.send_message(
            f"Merged **{source}** into **{target}**. Members and their characters now use level {target_cohort.level}."
        )

    @app_commands.command(name="cohorts", description="List cohorts and their registered player counts.")
    async def cohorts(self, interaction: discord.Interaction) -> None:
        """List every cohort and count its registered players."""
        async with async_session_maker() as session:
            cohort_counts = await CohortService.list_cohorts_with_player_counts(session)

        description = "\n".join(
            f"**{cohort.name}** — Level {cohort.level} · {count} player{'s' if count != 1 else ''}"
            for cohort, count in cohort_counts
        )
        embed = discord.Embed(
            title="Campaign cohorts",
            description=description or "No cohorts have been created yet.",
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    """Add the cohort command cog to the bot."""
    await bot.add_cog(CohortCog())
