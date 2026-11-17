"""Player and campaign registration commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from src.application.register_character import CharacterRegistrationError, register_character
from src.application.register_player import register_player
from src.database import async_session_maker
from src.models.character import Character, CharacterClass

CHARACTER_CLASS_CHOICES = [
    app_commands.Choice(name=character_class.value, value=character_class.value) for character_class in CharacterClass
]


class RegistrationCog(
    commands.GroupCog,
    group_name="register",
    group_description="Commands for registering campaign entities.",
):
    """Grouped commands for registering campaign entities."""

    @app_commands.command(name="player", description="Register yourself or another player to Vanguard.")
    async def player(
        self,
        interaction: discord.Interaction,
        player_name: str,
        member: discord.Member | None = None,
    ) -> None:
        """Register the invoking user or a selected member as a player."""
        target = member or interaction.user
        async with async_session_maker() as session:
            player = await register_player(
                session,
                discord_id=target.id,
                player_name=player_name,
            )

        if player is None:
            response = f"{target.mention} is already registered as **{player_name}**."
        else:
            response = f"Registered **{player_name}** ({target.mention}) to the **Vanguard** cohort."
        await interaction.response.send_message(response, ephemeral=False)

    @app_commands.command(name="character", description="Register your character.")
    @app_commands.choices(character_class=CHARACTER_CLASS_CHOICES)
    async def character(
        self,
        interaction: discord.Interaction,
        name: str,
        character_class: str,
        species: str,
    ) -> None:
        """Register a character for the invoking player."""
        async with async_session_maker() as session:
            result = await register_character(
                session,
                discord_id=interaction.user.id,
                name=name,
                class_name=CharacterClass(character_class),
                species=species,
            )

        if result is CharacterRegistrationError.PLAYER_NOT_REGISTERED:
            response = "You must register as a player before registering a character."
        elif result is CharacterRegistrationError.ACTIVE_CHARACTER_EXISTS:
            response = "You already have an active character."
        elif isinstance(result, Character):
            response = (
                f"Registered **{result.name}**, a **{result.species} {result.class_name.value}**, to your cohort."
            )
        else:
            raise RuntimeError("Character registration returned an unexpected result.")

        await interaction.response.send_message(response, ephemeral=False)


async def setup(bot: commands.Bot) -> None:
    """Add the registration command group to the bot."""
    await bot.add_cog(RegistrationCog())
