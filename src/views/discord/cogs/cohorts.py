"""Cohort-related Discord commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from src.database import async_session_maker
from src.services.cohort_service import CohortService


class CohortCog(commands.Cog):
    """Commands for viewing campaign cohorts."""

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
