"""Player, character, and cohort information commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy.exc import SQLAlchemyError

from src.application.campaign_access import can_review
from src.database import async_session_maker
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService
from src.utils import log
from src.views.discord.autocomplete import autocomplete_from
from src.views.discord.permissions import campaign_guild, permission, roles

cohort_autocomplete = autocomplete_from(CohortService.list_matching_cohort_names)


async def show_character_info(
    interaction: discord.Interaction,
    member: discord.Member | None = None,
) -> None:
    """Show information about a player's active character."""
    await interaction.response.defer()
    target = member or interaction.user
    try:
        async with async_session_maker() as session:
            player = await PlayerService.get_by_discord_id(session, target.id)
            character = await PlayerService.get_active_character(session, player.id) if player is not None else None
    except SQLAlchemyError as exc:
        log.opt(exception=exc).error("Could not load character status for Discord member {}", target.id)
        await interaction.followup.send("Kevin could not load your character status. Try again shortly.")
        return

    if player is None:
        response = f"{target.mention} is not registered as a player."
    elif character is None:
        response = f"{target.mention} has no active character."
    else:
        embed = discord.Embed(title=character.name, color=discord.Color.blurple())
        embed.add_field(name="Player", value=player.player_name, inline=True)
        embed.add_field(name="Class", value=character.class_name or "—", inline=True)
        embed.add_field(name="Species", value=character.species or "—", inline=True)
        embed.add_field(name="Level", value=str(character.level), inline=True)
        embed.add_field(name="Cohort", value=character.cohort.name if character.cohort else "—", inline=True)
        embed.add_field(
            name="Foundry", value=f"Actor.{character.foundry_actor_id}" if character.foundry_actor_id else "Not linked"
        )
        embed.add_field(name="Credits", value=f"{character.credits:,}", inline=True)
        if character.ledger_thread_id is not None:
            ledger_url = f"https://discord.com/channels/{interaction.guild_id}/{character.ledger_thread_id}"
            embed.add_field(name="Ledger", value=f"[Open character ledger]({ledger_url})", inline=True)
        embed.add_field(name="Created", value=discord.utils.format_dt(character.created_at, style="R"), inline=True)
        await interaction.followup.send(embed=embed)
        return

    await interaction.followup.send(response, allowed_mentions=discord.AllowedMentions.none())


class InfoCog(
    commands.GroupCog,
    group_name="info",
    group_description="Look up players, characters, and cohorts.",
):
    """Commands for looking up campaign information."""

    @app_commands.command(name="player", description="Show information about a registered player.")
    @permission("any")
    @campaign_guild()
    async def player(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ) -> None:
        """Show registration, GM, active character, and cohort details for a player."""
        target = member or interaction.user
        async with async_session_maker() as session:
            player = await PlayerService.get_by_discord_id(session, target.id)
            active_character = (
                await PlayerService.get_active_character(session, player.id) if player is not None else None
            )

        if player is None:
            await interaction.response.send_message(
                f"{target.mention} is not registered as a player.",
            )
            return

        embed = discord.Embed(title=f"Player: {player.player_name}", color=discord.Color.blurple())
        embed.add_field(name="Discord", value=target.mention, inline=True)
        embed.add_field(name="Registered", value=discord.utils.format_dt(player.created_at, style="R"), inline=True)
        is_gm = can_review(interaction.guild_id, roles(target))
        embed.add_field(name="Game Master", value="Yes" if is_gm else "No", inline=True)
        embed.add_field(name="Cohort", value=player.cohort.name, inline=True)
        embed.add_field(
            name="Active character",
            value=active_character.name if active_character is not None else "None",
            inline=True,
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="character", description="Show a player's active character.")
    @permission("any")
    @campaign_guild()
    async def character(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ) -> None:
        """Show basic information about the selected player's active character."""
        await show_character_info(interaction, member)

    async def cohort_name_autocomplete(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
        """Return cohort suggestions for the invoking slash command."""
        return await cohort_autocomplete(interaction, current)

    @app_commands.command(name="cohort", description="Show information about a campaign cohort.")
    @permission("any")
    @campaign_guild()
    @app_commands.autocomplete(cohort_name=cohort_name_autocomplete)
    async def cohort(
        self,
        interaction: discord.Interaction,
        cohort_name: str | None = None,
    ) -> None:
        """Show a named cohort or the invoking player's cohort."""
        async with async_session_maker() as session:
            if cohort_name is not None:
                cohort = await CohortService.get_cohort_by_name(session, cohort_name)
                not_found_message = f"No cohort named **{cohort_name}** was found."
            else:
                player = await PlayerService.get_by_discord_id(session, interaction.user.id)
                cohort = player.cohort if player is not None else None
                not_found_message = "You are not registered as a player and do not have a cohort."

            if cohort is None:
                await interaction.response.send_message(
                    not_found_message,
                )
                return

            player_count = await CohortService.count_players_in_cohort(session, cohort.id)

        embed = discord.Embed(title=cohort.name, color=discord.Color.blurple())
        embed.add_field(name="Level", value=str(cohort.level), inline=True)
        embed.add_field(name="Players", value=str(player_count), inline=True)
        if cohort.description:
            embed.description = cohort.description
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    """Add the information commands cog to the bot."""
    await bot.add_cog(InfoCog())
