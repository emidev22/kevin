"""Player status Discord command."""

import discord
from discord import app_commands
from discord.ext import commands

from src.views.discord.cogs.info import show_character_info
from src.views.discord.permissions import campaign_guild, permission


class StatusCog(commands.Cog):
    """Commands for quickly checking the invoking player's status."""

    @app_commands.command(name="status", description="Show your active character status.")
    @permission("any")
    @campaign_guild()
    async def status(self, interaction: discord.Interaction) -> None:
        """Show the invoking player's active character information."""
        await show_character_info(interaction)


async def setup(bot: commands.Bot) -> None:
    """Add the status command cog to the bot."""
    await bot.add_cog(StatusCog())
