"""Main entrypoint for the Kevin Discord operations bot."""

import asyncio
import sys
import time

import discord
from discord.ext import commands

from src.config import settings
from src.controllers.seeder import seed_initial_campaign_data
from src.database import async_session_maker, check_database_connection
from src.utils import log, setup_logging


class KevinBot(commands.Bot):
    """Core Discord bot client for the Spacemarch MMOTTRPG campaign."""

    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True  # Required for roster resolution and thread permissions
        intents.presences = False  # Disabled for efficiency
        intents.message_content = False  # Disabled (100% slash commands and UI interactions)

        super().__init__(
            command_prefix="!",
            intents=intents,
        )

    async def setup_hook(self) -> None:
        """Asynchronous initialization executed before the bot logs into Discord."""
        log.info("🔧 Verifying database connection...")
        if not await check_database_connection():
            log.error("🛑 Startup failed: PostgreSQL is unreachable.")
            sys.exit(1)
        log.success("✅ PostgreSQL connected successfully.")

        # Seed initial campaign baseline data (Turn 1 & Vanguard Cohort)
        async with async_session_maker() as session:
            await seed_initial_campaign_data(session)

        # Register core diagnostic /hello slash command
        @self.tree.command(name="hello", description="Say hello and check bot & database status.")
        async def hello(interaction: discord.Interaction) -> None:
            """Greets the user and measures live database and gateway latency."""
            db_start = time.perf_counter()
            db_ok = await check_database_connection()
            db_latency_ms = (time.perf_counter() - db_start) * 1000

            ws_latency_ms = round(self.latency * 1000)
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

        # Sync commands instantly to dev guild if configured
        if settings.DISCORD_GUILD_ID:
            guild_obj = discord.Object(id=settings.DISCORD_GUILD_ID)
            self.tree.copy_global_to(guild=guild_obj)
            await self.tree.sync(guild=guild_obj)
            log.info(f"⚡ Slash commands synced instantly to Guild ID: {settings.DISCORD_GUILD_ID}")
        else:
            await self.tree.sync()
            log.info("🌐 Slash commands synced globally.")

    async def on_ready(self) -> None:
        """Fires when the client has successfully established a Gateway session."""
        assert self.user is not None
        log.success(f"🚀 Kevin logged in as: {self.user.name}#{self.user.discriminator} (ID: {self.user.id})")


async def main() -> None:
    """Initializes and runs the bot client."""
    # 1. Initialize Loguru formatting first
    setup_logging(enable_sql_logs=(settings.ENVIRONMENT == "development"))

    # 2. Run bot client
    bot = KevinBot()
    async with bot:
        await bot.start(settings.DISCORD_TOKEN.get_secret_value())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("👋 Kevin shut down cleanly.")
