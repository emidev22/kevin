"""Discord commands for retraining requests and progress."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from src.application import ledger, retraining
from src.config import settings
from src.database import async_session_maker
from src.utils import log
from src.views.discord.approvals import approval_view, notify_gms
from src.views.discord.character_ledgers import publish_character_ledger
from src.views.discord.permissions import roles

if TYPE_CHECKING:
    from src.models.retraining import RetrainingProject

Amount = app_commands.Range[int, 1, ledger.MAX_BALANCE]


def summary(project: RetrainingProject) -> str:
    """Render the project status without triggering mentions."""
    change = discord.utils.escape_mentions(discord.utils.escape_markdown(project.change))
    return (
        f"**{project.status.capitalize()}** · {change}\n"
        f"Progress: **{project.days_spent}/{project.days_required} DT** · Request `{project.id.hex[:8]}`"
    )


class RetrainingCog(commands.GroupCog, group_name="retrain", group_description="Request and track retraining"):
    """Keep retraining decisions and downtime spending visible in Discord."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Limit retraining commands to the campaign server."""
        if interaction.guild_id is not None and interaction.guild_id == settings.DISCORD_GUILD_ID:
            return True
        await interaction.response.send_message("Use this command in the campaign server.")
        return False

    @app_commands.command(description="Submit a retraining change for GM approval.")
    async def request(self, interaction: discord.Interaction, change: app_commands.Range[str, 1, 300]) -> None:
        """Request a change for the player's active character."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.request(session, interaction.user.id, change)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        message = await interaction.followup.send(
            f"{summary(project)}\nAwaiting GM approval.",
            view=approval_view("retrain", interaction.user.id, project.id),
            allowed_mentions=discord.AllowedMentions.none(),
            wait=True,
        )
        if not await notify_gms(interaction, message, "retrain", project.id, "Retraining approval requested"):
            await interaction.followup.send(
                "The GM approval notification could not be posted. A GM can approve using the button above."
            )

    @app_commands.command(description="Approve a player's retraining request at the default or specified DT cost.")
    @app_commands.describe(request_code="Request code shown when the player submitted the change")
    async def approve(
        self,
        interaction: discord.Interaction,
        player: discord.Member,
        request_code: str,
        cost: Amount = retraining.DEFAULT_COST,
    ) -> None:
        """Approve the selected player's open request."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.review(
                    session,
                    guild_id=interaction.guild_id,
                    role_ids=roles(interaction.user),
                    player_id=player.id,
                    request_code=request_code,
                    cost=cost,
                )
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        name = discord.utils.escape_markdown(player.display_name)
        await interaction.followup.send(
            f"Retraining approved for **{name}**.\n{summary(project)}", allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(description="Spend downtime on your approved retraining request.")
    async def spend(self, interaction: discord.Interaction, days: Amount) -> None:
        """Track time spent and publish the debit through the ledger."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.spend(
                    session, discord_id=interaction.user.id, days=days, interaction_id=interaction.id
                )
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        if project is None:
            await interaction.followup.send("This retraining spend was already recorded.")
            return
        interaction.client.dispatch("campaign_work_added")
        if isinstance(interaction.user, discord.Member) and interaction.client.user is not None:
            try:
                await publish_character_ledger(interaction.user, interaction.client.user.id)
            except (discord.HTTPException, ledger.LedgerError, ValueError) as exc:
                log.warning("Retraining ledger publication deferred ({})", type(exc).__name__)
        message = summary(project)
        if project.status == "completed":
            message += "\nApply the approved change in Foundry, then reimport your statistics."
        await interaction.followup.send(message)

    @app_commands.command(description="Show your retraining progress.")
    async def status(self, interaction: discord.Interaction) -> None:
        """Show the active character's most recent request."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                character = await ledger.active_character(session, interaction.user.id)
                project = await retraining.latest(session, character.id)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        await interaction.followup.send(summary(project) if project is not None else "No retraining requests yet.")

    @app_commands.command(description="Cancel your open retraining request. Spent downtime remains in the ledger.")
    async def cancel(self, interaction: discord.Interaction) -> None:
        """Cancel the player's open retraining request."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.cancel(session, interaction.user.id)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        await interaction.followup.send(summary(project))


async def setup(bot: commands.Bot) -> None:
    """Install the retraining commands."""
    await bot.add_cog(RetrainingCog())
