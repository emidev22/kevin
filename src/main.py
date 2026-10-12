"""Main entrypoint for the Kevin Discord bot."""

import asyncio
import sys
import time

import discord
from discord.ext import commands

from src.config import settings
from src.database import check_database_connection


class KevinBot(commands.Bot):
    """Core Discord bot client for the campaign operations platform."""

    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True  # Required for roster resolution & thread access
        intents.presences = False  # Disabled for efficiency
        intents.message_content = False  # Disabled (100% slash commands & UI interactions)

        super().__init__(
            command_prefix="!",  # Fallback prefix; primary interface is slash commands
            intents=intents,
        )

    async def setup_hook(self) -> None:
        """Asynchronous initialization executed before the bot logs into Discord."""
        print("🔧 Verifying database connection...")
        if not await check_database_connection():
            print("🛑 Startup failed: PostgreSQL is unreachable. Check Docker container.")
            sys.exit(1)
        print("✅ PostgreSQL connected successfully.")

        # Register core /hello slash command
        @self.tree.command(name="hello", description="Say hello and check bot & database status.")
        async def hello(interaction: discord.Interaction) -> None:
            """Greets the user and measures live database and gateway latency."""
            # Measure database query round-trip time
            db_start = time.perf_counter()
            db_ok = await check_database_connection()
            db_latency_ms = (time.perf_counter() - db_start) * 1000

            # Calculate Discord websocket gateway latency
            ws_latency_ms = round(self.latency * 1000)

            # Build response embed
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

        # Sync commands instantly to development guild if configured
        if settings.DISCORD_GUILD_ID:
            guild_obj = discord.Object(id=settings.DISCORD_GUILD_ID)
            self.tree.copy_global_to(guild=guild_obj)
            await self.tree.sync(guild=guild_obj)
            print(f"⚡ Slash commands synced instantly to Guild ID: {settings.DISCORD_GUILD_ID}")
        else:
            await self.tree.sync()
            print("🌐 Slash commands synced globally (may take up to 1 hour to propagate).")

    async def on_ready(self) -> None:
        """Fires when the client has successfully established a Gateway session."""
        assert self.user is not None
        print("==================================================")
        print(f"🚀 Kevin logged in as: {self.user.name}#{self.user.discriminator}")
        print(f"🆔 Bot ID: {self.user.id}")
        print(f"🌐 Connected to {len(self.guilds)} server(s)")
        print("==================================================")


async def main() -> None:
    """Initializes and runs the bot client."""
    bot = KevinBot()
    async with bot:
        await bot.start(settings.DISCORD_TOKEN.get_secret_value())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Kevin shut down cleanly.")
