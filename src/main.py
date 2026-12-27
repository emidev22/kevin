"""Main entrypoint for the Kevin Discord operations bot."""

import asyncio
import sys

import discord
from discord.ext import commands

from src.application.onboarding import queue_missing_player_setups
from src.application.seeder import ensure_default_cohort
from src.config import settings
from src.database import async_session_maker, check_database_connection
from src.utils import log, setup_logging
from src.views.discord.permissions import AccessDenied

DISCORD_EXTENSIONS = (
    "src.views.discord.approvals",
    "src.views.discord.cogs.character_statistics",
    "src.views.discord.cogs.cohorts",
    "src.views.discord.cogs.crafting",
    "src.views.discord.cogs.cycles",
    "src.views.discord.cogs.registration",
    "src.views.discord.cogs.resources",
    "src.views.discord.cogs.shopping",
    "src.views.discord.cogs.inventory",
    "src.views.discord.cogs.missions",
    "src.views.discord.cogs.update_clock",
    "src.views.discord.cogs.health",
    "src.views.discord.cogs.info",
    "src.views.discord.cogs.status",
)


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

        @self.tree.error
        async def command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError) -> None:
            if isinstance(error, AccessDenied):
                await interaction.response.send_message(
                    str(error), ephemeral=interaction.channel_id == settings.DISCORD_CYCLE_CHANNEL_ID
                )
                return
            await discord.app_commands.CommandTree.on_error(self.tree, interaction, error)

        # Ensure the default campaign cohort exists.
        async with async_session_maker() as session:
            await ensure_default_cohort(session)
            await queue_missing_player_setups(session)

        for extension in DISCORD_EXTENSIONS:
            await self.load_extension(extension)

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
