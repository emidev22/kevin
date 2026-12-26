"""Shared Discord commands for credits, downtime, and UPBs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands

from src.application import character_statistics, earn_income, ledger, payments
from src.application.campaign_access import is_campaign_guild
from src.database import async_session_maker
from src.models.transaction import ResourceType, TransactionType
from src.utils import log
from src.views.discord.character_ledgers import publish_character_ledger, receipt
from src.views.discord.cogs.retraining import request_retraining
from src.views.discord.permissions import campaign_guild, permission, require_player_access, roles

if TYPE_CHECKING:
    from discord.ext import commands

Amount = app_commands.Range[int, 1, ledger.MAX_BALANCE]
Comment = app_commands.Range[str, 1, 500]


async def publish_ledger(interaction: discord.Interaction, member: discord.Member) -> str:
    """Return the ledger link or a message describing the publication status."""
    bot = interaction.client.user
    if bot is None:
        return "Forum publication is pending."
    try:
        thread = await publish_character_ledger(member, bot.id)
    except (discord.HTTPException, ledger.LedgerError, ValueError) as exc:
        log.warning("Ledger publication failed for Discord member {} ({})", member.id, type(exc).__name__)
        return "Forum publication is pending. The Global Update Clock will retry it, or you can use /sync."
    return thread.jump_url if thread else "Ledger forum publication is unavailable."

@app_commands.command(description="Retry publishing outstanding public ledger receipts.")
@permission("any")
@campaign_guild()
async def sync(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
    """Refresh the entire character ledger across all resources."""
    owner = player or interaction.user
    try:
        require_player_access(interaction, owner.id)
        if not isinstance(owner, discord.Member):
            raise ledger.LedgerError("Use this command in the campaign server.")
    except ledger.LedgerError as exc:
        await interaction.response.send_message(str(exc))
        return
    await interaction.response.defer()
    await interaction.followup.send(await publish_ledger(interaction, owner))

def resource_group(name: str, resource: ResourceType) -> app_commands.Group:
    """Build a consistent interface for one campaign resource."""
    group = app_commands.Group(name=name, description=f"Manage {resource.value}.")

    async def change(
        interaction: discord.Interaction,
        kind: TransactionType,
        amount: int,
        comment: str | None,
        player: discord.Member | None,
        recipient: discord.Member | None = None,
    ) -> None:
        await interaction.response.defer()
        owner = player or interaction.user
        try:
            async with async_session_maker() as session:
                recorded = await ledger.transact(
                    session,
                    resource=resource,
                    kind=kind,
                    amount=amount,
                    interaction_id=interaction.id,
                    author_id=interaction.user.id,
                    owner_id=owner.id,
                    guild_id=interaction.guild_id,
                    role_ids=roles(interaction.user),
                    comment=comment,
                    recipient_id=recipient.id if recipient else None,
                )
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return

        interaction.client.dispatch("campaign_work_added")
        results = [
            await publish_ledger(interaction, member)
            for member in (owner, recipient)
            if isinstance(member, discord.Member)
        ]
        status = "Transaction recorded." if recorded else "This transaction was already recorded."
        await interaction.followup.send("\n".join([status, *results]))

    @group.command(name="balance", description="Show the balance and ledger link.")
    @permission("any")
    @campaign_guild()
    async def show_balance(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        owner = player or interaction.user
        try:
            require_player_access(interaction, owner.id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner.id)
                pending = await payments.pending_amount(session, character.id, resource)
            message = f"**{ledger.balance(character, resource):,} {resource.value}**"
            if pending:
                message += f"\nPending: **{pending:,} {resource.value}**. Spend to make room for payment."
            if character.ledger_thread_id:
                message += f"\nhttps://discord.com/channels/{interaction.guild_id}/{character.ledger_thread_id}"
        except ledger.LedgerError as exc:
            message = str(exc)
        await interaction.response.send_message(message)

    @group.command(name="history", description="Show the most recent operations for this resource.")
    @permission("any")
    @campaign_guild()
    async def history(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        owner = player or interaction.user
        try:
            require_player_access(interaction, owner.id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner.id)
                entries = await ledger.recent_transactions(session, character.id, resource)
            embed = discord.Embed(
                title=f"Recent {resource.value} transactions",
                description="\n\n".join(map(receipt, entries)) or "No transactions yet.",
            )
            if character.ledger_thread_id:
                embed.url = f"https://discord.com/channels/{interaction.guild_id}/{character.ledger_thread_id}"
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc))
            return
        await interaction.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @group.command(description="Record resource spending. Comments are public.")
    @permission("any")
    @campaign_guild()
    async def spend(
        interaction: discord.Interaction,
        amount: Amount,
        comment: Comment | None = None,
        player: discord.Member | None = None,
    ) -> None:
        await change(interaction, TransactionType.SPEND, amount, comment, player)

    @group.command(description="Record a resource gain. Comments are public.")
    @permission("any")
    @campaign_guild()
    async def gain(
        interaction: discord.Interaction,
        amount: Amount,
        comment: Comment | None = None,
        player: discord.Member | None = None,
    ) -> None:
        await change(interaction, TransactionType.GAIN, amount, comment, player)

    if resource is ResourceType.DOWNTIME:

        @group.command(name="retrain", description="Request retraining for GM approval.")
        @permission("player")
        @campaign_guild()
        async def retrain(interaction: discord.Interaction, change: app_commands.Range[str, 1, 300]) -> None:
            await request_retraining(interaction, change)

        async def income_skills(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
            if not is_campaign_guild(interaction.guild_id):
                return []
            try:
                async with async_session_maker() as session:
                    export = await character_statistics.get_statistics(session, interaction.user.id)
            except character_statistics.StatisticsError, ledger.LedgerError:
                return []
            term = current.strip().casefold()
            return [
                app_commands.Choice(name=skill.label[:100], value=key)
                for key, skill in earn_income.eligible_skills(export).items()
                if 0 < len(key) <= 100 and term in skill.label.casefold()
            ][:25]

        @group.command(name="earn-income", description="Spend downtime to earn credits with a trained skill.")
        @permission("player")
        @campaign_guild()
        @app_commands.autocomplete(skill=income_skills)
        @app_commands.describe(days="Number of downtime days to work", skill="Crafting, Performance, or Lore")
        async def earn(interaction: discord.Interaction, skill: str, days: Amount = 1) -> None:
            await interaction.response.defer()
            try:
                async with async_session_maker() as session:
                    outcome = await earn_income.work(
                        session,
                        discord_id=interaction.user.id,
                        guild_id=interaction.guild_id,
                        interaction_id=interaction.id,
                        skill_key=skill,
                        days=days,
                    )
            except (character_statistics.StatisticsError, ledger.LedgerError) as exc:
                await interaction.followup.send(str(exc))
                return
            if outcome is None:
                await interaction.followup.send("This Earn Income check was already recorded.")
                return
            task, result = outcome
            interaction.client.dispatch("campaign_work_added")
            message = (
                f"**{result.degree}** on a level {task.level} task "
                f"(d20 {result.die}, total {result.total:g} vs DC {task.dc}).\n"
                f"Spent **{result.days_worked} DT** and earned **{result.credits:,} credits** "
                f"({result.daily_pay:,} per day)."
            )
            if isinstance(interaction.user, discord.Member):
                message += "\n" + await publish_ledger(interaction, interaction.user)
            await interaction.followup.send(message)

    else:

        @group.command(description="Transfer resources to another player. Comments are public.")
        @permission("any")
        @campaign_guild()
        async def transfer(
            interaction: discord.Interaction,
            amount: Amount,
            recipient: discord.Member,
            comment: Comment | None = None,
            player: discord.Member | None = None,
        ) -> None:
            await change(interaction, TransactionType.TRANSFER, amount, comment, player, recipient)

    return group


async def setup(bot: commands.Bot) -> None:
    """Install the resource groups and shared ledger sync command."""
    bot.tree.add_command(sync)
    for name, resource in (
        ("credits", ResourceType.CREDITS),
        ("dt", ResourceType.DOWNTIME),
        ("upb", ResourceType.UPBS),
    ):
        bot.tree.add_command(resource_group(name, resource))


async def teardown(bot: commands.Bot) -> None:
    """Remove all resource groups when the extension unloads."""
    for name in ("credits", "dt", "upb", "sync"):
        bot.tree.remove_command(name)
