"""Health and diagnostic Discord commands."""

from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

from src.config import settings
from src.database import check_database_connection
from src.views.discord.permissions import campaign_guild, permission


class HealthCog(commands.Cog):
    """Commands for checking bot and dependency health."""

    @app_commands.command(name="hello", description="Say hello and check bot & database status.")
    @permission("any")
    @campaign_guild()
    async def hello(self, interaction: discord.Interaction) -> None:
        """Greet the user and report database and gateway latency."""
        db_start = time.perf_counter()
        db_ok = await check_database_connection()
        db_latency_ms = (time.perf_counter() - db_start) * 1000

        ws_latency_ms = round(interaction.client.latency * 1000)
        status_color = discord.Color.green() if db_ok else discord.Color.red()
        db_icon = "🟢" if db_ok else "🔴"

        embed = discord.Embed(
            title="👋 Greetings, Operative!",
            description=(
                f"Hello {interaction.user.mention}! **Kevin** is online and standing by.\n\n"
                f"📡 **Discord Gateway:** `{ws_latency_ms}ms`\n"
                f"{db_icon} **PostgreSQL:** `{db_latency_ms:.1f}ms`"
            ),
            color=status_color,
        )
        embed.set_footer(text=f"Environment: {settings.ENVIRONMENT}")
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    """Add the health command cog to the bot."""
    await bot.add_cog(HealthCog())
