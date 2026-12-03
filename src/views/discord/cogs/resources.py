"""Shared Discord commands for credits, downtime, and UPBs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from sqlmodel import select

from src.application import ledger
from src.database import async_session_maker
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType
from src.utils import log
from src.views.discord.character_ledgers import publish_character_ledger, receipt
from src.views.discord.cogs.registration import roles

if TYPE_CHECKING:
    from discord.ext import commands

Amount = app_commands.Range[int, 1, ledger.MAX_BALANCE]
Comment = app_commands.Range[str, 1, 500]


def resource_group(name: str, resource: ResourceType) -> app_commands.Group:
    """Build a consistent interface for one campaign resource."""
    group = app_commands.Group(name=name, description=f"Manage {resource.value}.")

    async def publish(interaction: discord.Interaction, member: discord.Member) -> str:
        bot = interaction.client.user
        if bot is None:
            return "Forum publication is pending."
        try:
            thread = await publish_character_ledger(member, bot.id)
        except (discord.HTTPException, ledger.LedgerError, ValueError) as exc:
            log.warning("Ledger publication failed for Discord member {} ({})", member.id, type(exc).__name__)
            return "Forum publication is pending. The Global Update Clock will retry it, or you can use /sync."
        return thread.jump_url if thread else "Ledger forum publication is unavailable."

    async def change(
        interaction: discord.Interaction,
        kind: TransactionType,
        amount: int,
        comment: str | None,
        player: discord.Member | None,
        recipient: discord.Member | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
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
            await interaction.followup.send(str(exc), ephemeral=True)
            return

        interaction.client.dispatch("campaign_work_added")
        results = [
            await publish(interaction, member) for member in (owner, recipient) if isinstance(member, discord.Member)
        ]
        status = "Transaction recorded." if recorded else "This transaction was already recorded."
        await interaction.followup.send("\n".join([status, *results]), ephemeral=True)

    @group.command(name="balance", description="Show the balance and ledger link.")
    async def show_balance(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        owner = player or interaction.user
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner.id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner.id)
            message = f"**{ledger.balance(character, resource):,} {resource.value}**"
            if character.ledger_thread_id:
                message += f"\nhttps://discord.com/channels/{interaction.guild_id}/{character.ledger_thread_id}"
        except ledger.LedgerError as exc:
            message = str(exc)
        await interaction.response.send_message(message, ephemeral=True)

    @group.command(name="history", description="Show the most recent operations for this resource.")
    async def history(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        owner = player or interaction.user
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner.id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner.id)
                entries = (
                    await session.exec(
                        select(LedgerTransaction)
                        .where(LedgerTransaction.character_id == character.id, LedgerTransaction.resource == resource)
                        .order_by(LedgerTransaction.created_at.desc(), LedgerTransaction.id.desc())
                        .limit(5)
                    )
                ).all()
            embed = discord.Embed(
                title=f"Recent {resource.value} transactions",
                description="\n\n".join(map(receipt, entries)) or "No transactions yet.",
            )
            if character.ledger_thread_id:
                embed.url = f"https://discord.com/channels/{interaction.guild_id}/{character.ledger_thread_id}"
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.send_message(
            embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @group.command(description="Record resource spending. Comments are public.")
    async def spend(
        interaction: discord.Interaction,
        amount: Amount,
        comment: Comment | None = None,
        player: discord.Member | None = None,
    ) -> None:
        await change(interaction, TransactionType.SPEND, amount, comment, player)

    @group.command(description="Record a resource gain. Comments are public.")
    async def gain(
        interaction: discord.Interaction,
        amount: Amount,
        comment: Comment | None = None,
        player: discord.Member | None = None,
    ) -> None:
        await change(interaction, TransactionType.GAIN, amount, comment, player)

    if resource is not ResourceType.DOWNTIME:

        @group.command(description="Transfer resources to another player. Comments are public.")
        async def transfer(
            interaction: discord.Interaction,
            amount: Amount,
            recipient: discord.Member,
            comment: Comment | None = None,
            player: discord.Member | None = None,
        ) -> None:
            await change(interaction, TransactionType.TRANSFER, amount, comment, player, recipient)

    @group.command(description="Retry publishing outstanding public ledger receipts.")
    async def sync(interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        owner = player or interaction.user
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner.id)
            if not isinstance(owner, discord.Member):
                raise ledger.LedgerError("Use this command in the campaign server.")
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await publish(interaction, owner), ephemeral=True)

    return group


async def setup(bot: commands.Bot) -> None:
    """Install the resource groups."""
    for name, resource in (
        ("credits", ResourceType.CREDITS),
        ("dt", ResourceType.DOWNTIME),
        ("upb", ResourceType.UPBS),
    ):
        bot.tree.add_command(resource_group(name, resource))


async def teardown(bot: commands.Bot) -> None:
    """Remove all resource groups when the extension unloads."""
    for name in ("credits", "dt", "upb"):
        bot.tree.remove_command(name)
