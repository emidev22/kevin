"""Provision a public forum thread for a campaign character."""

import discord
from sqlmodel import select

from src.application.ledger import active_character, balance_summary
from src.application.onboarding import lock_member
from src.config import settings
from src.database import async_session_maker
from src.models.transaction import LedgerTransaction
from src.services.player_service import PlayerService
from src.views.discord import forum_threads


async def ensure_character_ledger(member: discord.Member) -> discord.Thread | None:
    """Create or recover the active character's post and subscribe its owner."""
    forum_id = settings.DISCORD_LEDGER_FORUM_ID
    if forum_id is None:
        return None
    channel = member.guild.get_channel(forum_id) or await member.guild.fetch_channel(forum_id)
    if not isinstance(channel, discord.ForumChannel) or channel.guild.id != member.guild.id:
        raise ValueError("The ledger channel must be a forum in the campaign guild.")

    async with async_session_maker() as session:
        await lock_member(session, member.id)
        player = await PlayerService.get_by_discord_id(session, member.id)
        character = await PlayerService.get_active_character(session, player.id) if player else None
        if character is None:
            return None
        if character.ledger_thread_id is None:
            title = f"{character.name[:60]} · {character.id}"
            thread = await forum_threads.find_by_title(channel, title)
            if thread is None:
                thread = await forum_threads.create(
                    channel,
                    title=title,
                    content=balance_summary(character),
                    reason="Create campaign character ledger",
                )
            character.ledger_thread_id = thread.id
            await session.commit()
        else:
            existing = member.guild.get_thread(character.ledger_thread_id)
            existing = existing or await member.guild.fetch_channel(character.ledger_thread_id)
            if not isinstance(existing, discord.Thread) or existing.parent_id != forum_id:
                raise ValueError("The stored ledger post is outside the configured forum.")
            thread = existing
    await forum_threads.add_member(thread, member)
    return thread


def receipt(entry: LedgerTransaction) -> str:
    """Show the signed delta, author, and optional public comment."""
    description = discord.utils.escape_markdown(entry.description[:250])
    message = (
        f"**{entry.amount:+,} {entry.resource.value}** · {description} · <@{entry.authorizer_discord_id}>"
        f" · {discord.utils.format_dt(entry.created_at, style='f')}"
    )
    if entry.user_notes:
        message += "\n" + discord.utils.escape_markdown(entry.user_notes[:500])
    return message


async def publish_character_ledger(member: discord.Member, bot_id: int) -> discord.Thread | None:
    """Publish unsent receipts and refresh the opening balance summary."""
    thread = await ensure_character_ledger(member)
    if thread is None:
        return None
    async with async_session_maker() as session:
        await lock_member(session, member.id)
        character = await active_character(session, member.id)
        if character.ledger_thread_id != thread.id:
            return None
        pending = (
            await session.exec(
                select(LedgerTransaction)
                .where(LedgerTransaction.character_id == character.id, LedgerTransaction.ledger_message_id.is_(None))
                .order_by(LedgerTransaction.created_at, LedgerTransaction.id)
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
        await forum_threads.edit(thread, content=balance_summary(character))
        await session.commit()
    return thread
