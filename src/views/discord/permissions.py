"""Translate Discord members into inputs for application authorization."""

import discord


def roles(member: discord.Member | discord.User) -> set[int]:
    """Return current role IDs, or an empty set outside a guild."""
    return {role.id for role in member.roles} if isinstance(member, discord.Member) else set()
