"""Persistent GM approval buttons and notifications."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from uuid import UUID

import discord
from sqlmodel import col, select

from src.application import campaign_access, ledger, onboarding, retraining
from src.config import settings
from src.database import async_session_maker
from src.models.registration import Registration
from src.utils import log
from src.views.discord.permissions import roles

if TYPE_CHECKING:
    import re

    from discord.ext import commands

_thread_lock = asyncio.Lock()


class ApprovalButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"approval:(?P<kind>retrain|player):(?P<owner>[0-9]+):(?P<request>[0-9a-f]{32})",
):
    """Reconstruct a request-specific approval button after a bot restart."""

    def __init__(self, kind: str, owner: int, request_id: UUID) -> None:
        self.kind = kind
        self.owner = owner
        self.request_id = request_id
        super().__init__(
            discord.ui.Button(
                label="Approve",
                style=discord.ButtonStyle.success,
                custom_id=f"approval:{kind}:{owner}:{request_id.hex}",
            )
        )

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str]
    ) -> ApprovalButton:
        """Restore the exact approval target."""
        return cls(match["kind"], int(match["owner"]), UUID(hex=match["request"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        """Check current GM permissions and approve the original request."""
        if not campaign_access.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                if self.kind == "retrain":
                    project = await retraining.review(
                        session,
                        guild_id=interaction.guild_id,
                        role_ids=roles(interaction.user),
                        player_id=self.owner,
                        request_code=self.request_id.hex,
                        cost=retraining.DEFAULT_COST,
                    )
                    message = f"Retraining approved for <@{self.owner}> at {project.days_required} DT."
                else:
                    message = await onboarding.review(
                        session,
                        self.owner,
                        interaction.user.id,
                        interaction.guild_id,
                        roles(interaction.user),
                        is_gm=False,
                        application_id=self.request_id,
                    )
        except ledger.LedgerError as exc:
            message = str(exc)
        if message == "Application approved.":
            interaction.client.dispatch("campaign_work_added")
        await interaction.followup.send(message, allowed_mentions=discord.AllowedMentions.none())


def approval_view(kind: str, owner: int, request_id: UUID) -> discord.ui.View:
    """Build a persistent approval view for either request message."""
    view = discord.ui.View(timeout=None)
    view.add_item(ApprovalButton(kind, owner, request_id))
    return view


async def notify_gms(
    interaction: discord.Interaction, request_message: discord.Message, kind: str, request_id: UUID, detail: str
) -> bool:
    """Post the request to the shared GM approval thread."""
    if not interaction.guild or not settings.DISCORD_APPROVAL_CHANNEL_ID:
        return False
    try:
        channel = interaction.guild.get_channel(
            settings.DISCORD_APPROVAL_CHANNEL_ID
        ) or await interaction.guild.fetch_channel(settings.DISCORD_APPROVAL_CHANNEL_ID)
        if not isinstance(channel, discord.TextChannel):
            return False
        async with _thread_lock:
            thread = next((item for item in channel.threads if item.name == "Approvals"), None)
            if thread is None:
                async for archived in channel.archived_threads(limit=None):
                    if archived.name == "Approvals":
                        thread = await archived.edit(archived=False)
                        break
            if thread is None:
                thread = await channel.create_thread(
                    name="Approvals", type=discord.ChannelType.public_thread, reason="Campaign approval requests"
                )
        await thread.send(
            f"**{detail}** · <@{interaction.user.id}>\n{request_message.jump_url}",
            view=approval_view(kind, interaction.user.id, request_id),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return True
    except discord.HTTPException as exc:
        log.warning("Approval notification could not be posted ({})", exc.status)
        return False


async def pending_application_id(discord_id: int) -> UUID | None:
    """Look up the pending application just submitted by this member."""
    async with async_session_maker() as session:
        application = (
            await session.exec(
                select(Registration).where(
                    Registration.discord_id == discord_id,
                    col(Registration.is_character).is_(False),
                    Registration.state == "pending",
                )
            )
        ).first()
        return application.id if application else None


async def setup(bot: commands.Bot) -> None:
    """Register persistent approval buttons."""
    bot.add_dynamic_items(ApprovalButton)
