"""Reusable operations on Discord forum posts and their starter messages."""

import discord


async def create(forum: discord.ForumChannel, *, title: str, content: str, reason: str | None = None) -> discord.Thread:
    """Create a forum post with mentions disabled."""
    post = await forum.create_thread(
        name=title, content=content, reason=reason, allowed_mentions=discord.AllowedMentions.none()
    )
    return post.thread


async def edit(thread: discord.Thread, *, title: str | None = None, content: str | None = None) -> discord.Thread:
    """Update the post title or its starter message."""
    if title is not None:
        thread = await thread.edit(name=title)
    if content is not None:
        starter = await thread.fetch_message(thread.id)
        await starter.edit(content=content, allowed_mentions=discord.AllowedMentions.none())
    return thread


async def set_archived(thread: discord.Thread, archived: bool) -> discord.Thread:
    """Archive or reopen a forum post."""
    return await thread.edit(archived=archived)


async def add_member(thread: discord.Thread, member: discord.abc.Snowflake) -> None:
    """Subscribe a Discord member to the post."""
    await thread.add_user(member)


async def remove_member(thread: discord.Thread, member: discord.abc.Snowflake) -> None:
    """Remove a thread membership without changing public forum visibility."""
    await thread.remove_user(member)


async def find_by_title(forum: discord.ForumChannel, title: str) -> discord.Thread | None:
    """Recover a post by its stable title after an interrupted create."""
    for thread in await forum.guild.active_threads():
        if thread.parent_id == forum.id and thread.name == title:
            return thread
    async for thread in forum.archived_threads(limit=None):
        if thread.name == title:
            return thread
    return None
