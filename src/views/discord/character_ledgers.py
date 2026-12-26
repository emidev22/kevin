"""Provision public character ledgers and publish receipts."""

from contextlib import suppress
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import discord
from sqlalchemy import case, func
from sqlmodel import col, select

from src.application.campaign_access import lock_member
from src.application.ledger import active_character
from src.config import settings
from src.database import async_session_maker
from src.models.character import Character
from src.models.inventory_delivery import InventoryDelivery
from src.models.player import Player
from src.models.retraining import RetrainingProject
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType
from src.services.player_service import PlayerService
from src.utils import log
from src.views.discord import forum_threads

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


RESOURCE_LABELS = {ResourceType.CREDITS: "credits", ResourceType.DOWNTIME: "DT", ResourceType.UPBS: "UPBs"}


def balance_summary(character: Character) -> str:
    """Render the current balances in the forum post's opening message."""
    return (
        f"## Character ledger\n"
        f"**Credits** {character.credits:,}\n**Downtime** {character.downtime:,} DT\n**UPBs** {character.upbs:,}"
    )


def ledger_marker(character_id: UUID) -> discord.Embed:
    """Identify the ledger in its starter message so titles can be shared."""
    return discord.Embed().set_footer(text=f"Character ledger {character_id}")


async def recover_ledger(forum: discord.ForumChannel, character: Character) -> discord.Thread | None:
    """Find a bot-authored starter with this character's marker or its legacy title."""
    legacy_suffix = f" · {character.id}"
    marker = ledger_marker(character.id).footer.text
    async for thread in forum_threads.posts(forum):
        legacy = thread.name.endswith(legacy_suffix)
        if not legacy and thread.name != character.name:
            continue
        starter = await thread.fetch_message(thread.id)
        if starter.author.id != forum.guild.me.id:
            continue
        if legacy or any(embed.footer.text == marker for embed in starter.embeds):
            return thread
    return None


async def rename_legacy_ledger(thread: discord.Thread, character: Character) -> discord.Thread:
    """Remove the old title suffix while keeping the thread and its recovery marker."""
    if not thread.name.endswith(f" · {character.id}"):
        return thread
    archived = thread.archived
    if archived:
        thread = await forum_threads.set_archived(thread, False)
    try:
        starter = await thread.fetch_message(thread.id)
        await starter.edit(embed=ledger_marker(character.id), allowed_mentions=discord.AllowedMentions.none())
        thread = await forum_threads.edit(thread, title=character.name)
    finally:
        if archived:
            thread = await forum_threads.set_archived(thread, True)
    log.info("Removed the UUID suffix from ledger thread {}", thread.id)
    return thread


async def rename_linked_ledgers(guild: discord.Guild) -> None:
    """Clean up titles of existing linked ledgers when Discord becomes ready."""
    forum_id = settings.DISCORD_LEDGER_FORUM_ID
    if forum_id is None:
        return
    async with async_session_maker() as session:
        characters = (await session.exec(select(Character).where(col(Character.ledger_thread_id).is_not(None)))).all()
    for character in characters:
        thread_id = character.ledger_thread_id
        if thread_id is None:
            continue
        try:
            thread = guild.get_thread(thread_id) or await guild.fetch_channel(thread_id)
            if isinstance(thread, discord.Thread) and thread.parent_id == forum_id:
                await rename_legacy_ledger(thread, character)
        except discord.HTTPException as exc:
            log.warning("Could not check the ledger title for character {} ({})", character.id, exc.status)


async def character_ledger_thread(guild: discord.Guild, character: Character, owner_id: int) -> discord.Thread | None:
    """Find or create a ledger while the caller holds the player's database lock."""
    forum_id = settings.DISCORD_LEDGER_FORUM_ID
    if forum_id is None:
        return None
    if character.ledger_thread_id is not None:
        thread = guild.get_thread(character.ledger_thread_id) or await guild.fetch_channel(character.ledger_thread_id)
        if not isinstance(thread, discord.Thread) or thread.parent_id != forum_id:
            raise ValueError("The stored ledger post is outside the configured forum.")
        return await rename_legacy_ledger(thread, character)

    channel = guild.get_channel(forum_id) or await guild.fetch_channel(forum_id)
    if not isinstance(channel, discord.ForumChannel) or channel.guild.id != guild.id:
        raise ValueError("The ledger channel must be a forum in the campaign guild.")
    thread = await recover_ledger(channel, character)
    if thread is None:
        thread = await forum_threads.create(
            channel,
            title=character.name,
            content=balance_summary(character),
            embed=ledger_marker(character.id),
            reason="Create campaign character ledger",
        )
    member = guild.get_member(owner_id)
    if member is None:
        # Former members can still have a ledger for their historical characters.
        with suppress(discord.NotFound):
            member = await guild.fetch_member(owner_id)
    if member is not None:
        if thread.archived:
            thread = await forum_threads.set_archived(thread, False)
        await forum_threads.add_member(thread, member)
    character.ledger_thread_id = thread.id
    return await rename_legacy_ledger(thread, character)


async def ensure_character_ledger(member: discord.Member) -> discord.Thread | None:
    """Create or recover the active character's post and subscribe its owner."""
    if settings.DISCORD_LEDGER_FORUM_ID is None:
        return None
    async with async_session_maker() as session:
        await lock_member(session, member.id)
        player = await PlayerService.get_by_discord_id(session, member.id)
        character = await PlayerService.get_active_character(session, player.id) if player else None
        if character is None:
            return None
        thread = await character_ledger_thread(member.guild, character, member.id)
        await session.commit()
    return thread


def receipt(entry: LedgerTransaction) -> str:
    """Show the signed delta, author, and optional public comment."""
    description = discord.utils.escape_markdown(entry.description[:250])
    amount = (
        ""
        if entry.transaction_type == TransactionType.ACTIVITY
        else f"**{entry.amount:+,} {RESOURCE_LABELS[entry.resource]}** · "
    )
    message = (
        f"{amount}{description} · <@{entry.authorizer_discord_id}>"
        f" · {discord.utils.format_dt(entry.created_at, style='f')}"
    )
    if entry.user_notes:
        message += "\n" + discord.utils.escape_markdown(entry.user_notes[:500])
    return message


async def publish_character_ledger(member: discord.Member, bot_id: int) -> discord.Thread | None:
    """Publish unsent receipts and refresh the opening balance summary."""
    if settings.DISCORD_LEDGER_FORUM_ID is None:
        return None
    async with async_session_maker() as session:
        await lock_member(session, member.id)
        character = await active_character(session, member.id)
        thread = await character_ledger_thread(member.guild, character, member.id)
        if thread is None:
            return None
        thread = await publish_resource_receipts(session, character, thread, bot_id)
        await session.commit()
    return thread


async def publish_resource_receipts(
    session: AsyncSession, character: Character, thread: discord.Thread, bot_id: int
) -> discord.Thread:
    """Recover receipts by marker before publishing and updating balances."""
    pending = (
        await session.exec(
            select(LedgerTransaction)
            .where(LedgerTransaction.character_id == character.id, col(LedgerTransaction.ledger_message_id).is_(None))
            .order_by(col(LedgerTransaction.created_at), col(LedgerTransaction.id))
        )
    ).all()
    recovered: dict[str, int] = {}
    if pending:
        async for message in thread.history(limit=None, after=pending[0].created_at):
            if message.author.id == bot_id and message.embeds:
                marker = message.embeds[0].footer.text
                if marker and marker.startswith("Ledger receipt "):
                    recovered[marker] = message.id
    if thread.archived:
        thread = await forum_threads.set_archived(thread, False)
    for entry in pending:
        marker = f"Ledger receipt {entry.id}"
        message_id = recovered.get(marker)
        if message_id is None:
            embed = discord.Embed(description=receipt(entry))
            embed.set_footer(text=marker)
            message = await thread.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            message_id = message.id
        entry.ledger_message_id = message_id
    requests = (
        await session.exec(
            select(RetrainingProject)
            .where(RetrainingProject.character_id == character.id, RetrainingProject.status == "pending")
            .order_by(col(RetrainingProject.created_at))
        )
    ).all()
    content = balance_summary(character)
    if requests:
        content += "\n\n**Pending approval**\n" + "\n".join(
            f"• Retraining · {discord.utils.escape_mentions(discord.utils.escape_markdown(project.change[:300]))}"
            for project in requests
        )
    await forum_threads.edit(thread, content=content)
    return thread


async def due_character_ledgers(before: datetime) -> list[tuple[UUID, int]]:
    """Find missing posts and receipt updates for their original characters."""
    checked = col(Character.ledger_last_attempt_at)
    async with async_session_maker() as session:
        rows = await session.exec(
            select(Character.id, Player.discord_id)
            .select_from(Character)
            .join(Player, col(Character.player_id) == Player.id)
            .outerjoin(
                LedgerTransaction,
                (col(LedgerTransaction.character_id) == Character.id)
                & col(LedgerTransaction.ledger_message_id).is_(None),
            )
            .where(
                col(Character.ledger_thread_id).is_(None) | col(LedgerTransaction.id).is_not(None),
                checked.is_(None) | (checked < before),
            )
            .group_by(col(Character.id), col(Player.discord_id), checked, col(Character.created_at))
            .order_by(
                checked.asc().nulls_first(),
                func.coalesce(func.min(LedgerTransaction.created_at), Character.created_at),
                col(Character.id),
            )
            .limit(10)
        )
        return [(character_id, owner_id) for character_id, owner_id in rows.all()]


async def retry_character_ledger(
    guild: discord.Guild, bot_id: int, character_id: UUID, owner_id: int, before: datetime
) -> None:
    """Retry ledger creation and receipt publication without changing balances."""
    async with async_session_maker() as session:
        await lock_member(session, owner_id)
        character = await session.get(Character, character_id)
        if character is None or (character.ledger_last_attempt_at and character.ledger_last_attempt_at >= before):
            return
        pending = await session.exec(
            select(LedgerTransaction.id)
            .where(
                LedgerTransaction.character_id == character_id,
                col(LedgerTransaction.ledger_message_id).is_(None),
            )
            .limit(1)
        )
        if pending.first() is None and character.ledger_thread_id is not None:
            return
        character.ledger_last_attempt_at = datetime.now(UTC)
        try:
            async with session.begin_nested():
                thread = await character_ledger_thread(guild, character, owner_id)
                if thread is not None:
                    await publish_resource_receipts(session, character, thread, bot_id)
        finally:
            # A failed send stays pending, but advance its place in the retry queue.
            await session.commit()


async def due_inventory_receipts(before: datetime) -> list[UUID]:
    """Select inventory receipts missing a message or an outcome update."""
    checked = col(InventoryDelivery.ledger_checked_at)
    status = col(InventoryDelivery.status)
    expected = case((status.in_(("completed", "failed")), status), else_="queued")
    async with async_session_maker() as session:
        return list(
            (
                await session.exec(
                    select(InventoryDelivery.id)
                    .where(col(InventoryDelivery.ledger_status).is_distinct_from(expected))
                    .where(checked.is_(None) | (checked <= before))
                    .order_by(checked.asc().nulls_first(), col(InventoryDelivery.created_at))
                    .limit(10)
                )
            ).all()
        )


async def publish_inventory_receipt(guild: discord.Guild, bot_id: int, delivery_id: UUID) -> None:
    """Publish one receipt in the original character's ledger, even after retirement."""
    async with async_session_maker() as session:
        owner_id = (
            await session.exec(
                select(Player.discord_id)
                .join(Character, col(Character.player_id) == Player.id)
                .join(InventoryDelivery, col(InventoryDelivery.character_id) == Character.id)
                .where(InventoryDelivery.id == delivery_id)
            )
        ).one_or_none()
        if owner_id is None:
            return
        await lock_member(session, owner_id)
        delivery = await session.get(InventoryDelivery, delivery_id)
        if delivery is None:
            return
        status = delivery.status if delivery.status in ("completed", "failed") else "queued"
        if status == delivery.ledger_status:
            return
        character = await session.get(Character, delivery.character_id)
        if character is None:
            return
        delivery.ledger_checked_at = datetime.now(UTC)
        try:
            thread = await character_ledger_thread(guild, character, owner_id)
            if thread is not None:
                if thread.archived:
                    thread = await forum_threads.set_archived(thread, False)
                delivery.ledger_message_id = await send_inventory_receipt(thread, bot_id, delivery, status)
                delivery.ledger_status = status
        finally:
            # Persist the attempt and any recovered ledger thread even if Discord fails.
            await session.commit()


async def try_publish_inventory_receipt(guild: discord.Guild, bot_id: int, delivery_id: UUID) -> None:
    """Let an inventory delivery proceed when Discord publication is unavailable."""
    if not settings.DISCORD_LEDGER_FORUM_ID:
        return
    try:
        await publish_inventory_receipt(guild, bot_id, delivery_id)
    except Exception as exc:
        log.warning("Inventory receipt {} publication deferred ({})", delivery_id, type(exc).__name__)


async def send_inventory_receipt(thread: discord.Thread, bot_id: int, delivery: InventoryDelivery, status: str) -> int:
    """Edit the original receipt or recover it after an interrupted send."""
    marker = f"Inventory receipt {delivery.id}"
    item = discord.utils.escape_markdown((delivery.item_name or delivery.item_ref)[:200])
    action = "Grant" if delivery.kind == "add_item" else "Remove"
    if delivery.sale_credits is not None:
        action = "Sale"
    label = {"queued": "Queued", "completed": "Applied", "failed": "Failed"}[status]
    description = f"**{label}** · {action} {delivery.quantity:,} x {item} · <@{delivery.requested_by}>"
    if delivery.note:
        description += "\n" + discord.utils.escape_markdown(delivery.note[:500])
    embed = discord.Embed(description=description).set_footer(text=marker)
    mentions = discord.AllowedMentions.none()
    message_id = delivery.ledger_message_id
    if message_id is None:
        async for message in thread.history(limit=None, after=delivery.created_at):
            if message.author.id == bot_id and message.embeds and message.embeds[0].footer.text == marker:
                message_id = message.id
                break
    if message_id is not None:
        try:
            await thread.get_partial_message(message_id).edit(embed=embed, allowed_mentions=mentions)
            return message_id
        except discord.NotFound:
            pass
    return (await thread.send(embed=embed, allowed_mentions=mentions)).id
