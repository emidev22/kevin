"""Persistent GM approval buttons and notifications."""

from __future__ import annotations

import asyncio
import re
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
    from discord.ext import commands

_thread_lock = asyncio.Lock()
_MESSAGE_LINK = re.compile(r"https://(?:canary\.|ptb\.)?discord(?:app)?\.com/channels/(\d+)/(\d+)/(\d+)")


async def request_channel(
    interaction: discord.Interaction, channel_id: int
) -> discord.TextChannel | discord.Thread | None:
    """Resolve the original request channel even if it is outside the cache."""
    guild = interaction.guild
    if guild is None:
        return None
    channel = guild.get_channel_or_thread(channel_id) or await guild.fetch_channel(channel_id)
    return channel if isinstance(channel, (discord.TextChannel, discord.Thread)) else None


async def edit_approval(message: discord.Message, status: str, *, notification: bool = False) -> None:
    """Update one message independently of other Discord effects."""
    content = message.content
    if not notification:
        content = content.removesuffix("\nAwaiting GM approval.").removeprefix("**Pending**")
        if message.content.startswith("**Pending**"):
            content = "**Approved**" + content
    try:
        await message.edit(content=f"{content}\n{status}", view=None, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        log.warning("Approval message update failed ({})", exc.status)


async def update_request_message(
    interaction: discord.Interaction,
    status: str,
    *,
    owner: int | None = None,
    request_id: UUID | None = None,
    channel_id: int | None = None,
    message_id: int | None = None,
) -> None:
    """Use saved IDs for retraining and the final link on older GM notifications."""
    message = interaction.message
    notification = bool(
        message
        and message.content.startswith(
            ("**Retraining approval requested**", "**Player application awaiting approval**")
        )
    )
    if notification and message is not None and (channel_id is None or message_id is None):
        match = _MESSAGE_LINK.fullmatch(message.content.rsplit("\n", 1)[-1])
        if match and int(match[1]) == interaction.guild_id:
            channel_id, message_id = int(match[2]), int(match[3])
    original = message if not notification else None
    channel = original.channel if original else None
    if channel_id is not None and message_id is not None and (original is None or original.id != message_id):
        original = None
        try:
            channel = await request_channel(interaction, channel_id)
            if channel is not None:
                original = await channel.fetch_message(message_id)
        except discord.HTTPException as exc:
            log.warning("Approval request lookup failed ({})", exc.status)
    if original is not None:
        await edit_approval(original, status)
    if message is not None and message is not original:
        await edit_approval(message, status, notification=True)
    if owner is None or request_id is None or channel is None:
        return
    view = discord.ui.View(timeout=None)
    view.add_item(RetrainingPaymentButton(owner, request_id))
    try:
        await channel.send(
            f"<@{owner}> Your retraining request was approved. Use this button to spend the DT for this request.",
            view=view,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )
    except discord.HTTPException as exc:
        log.warning("Retraining payment notification failed ({})", exc.status)


class ApprovalButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"approval:(?P<kind>retraincost|retrain|player):(?P<owner>[0-9]+):(?P<request>[0-9a-f]{32})",
):
    """Reconstruct a request-specific approval button after a bot restart."""

    def __init__(self, kind: str, owner: int, request_id: UUID) -> None:
        self.kind = kind
        self.owner = owner
        self.request_id = request_id
        super().__init__(
            discord.ui.Button(
                label="Set cost and approve" if kind == "retraincost" else "Approve",
                style=discord.ButtonStyle.secondary if kind == "retraincost" else discord.ButtonStyle.success,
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
        if self.kind == "retraincost":
            await interaction.response.send_modal(RetrainingApprovalModal(self.owner, self.request_id))
            return
        await interaction.response.defer()
        approved = False
        project = None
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
                        reviewer_id=interaction.user.id,
                    )
                    message = f"Retraining approved for <@{self.owner}> at {project.days_required} DT."
                    approved = True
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
        else:
            if self.kind == "retrain" or message == "Application approved.":
                await update_request_message(
                    interaction,
                    message,
                    owner=self.owner if self.kind == "retrain" else None,
                    request_id=self.request_id if self.kind == "retrain" else None,
                    channel_id=project.request_channel_id if project is not None else None,
                    message_id=project.request_message_id if project is not None else None,
                )
        if approved or message == "Application approved.":
            interaction.client.dispatch("campaign_work_added")
        await interaction.followup.send(message, allowed_mentions=discord.AllowedMentions.none())


class RetrainingPaymentButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"retrainpay:(?P<owner>[0-9]+):(?P<request>[0-9a-f]{32})",
):
    """Spend the remaining approved retraining cost once for its owner."""

    def __init__(self, owner: int, request_id: UUID) -> None:
        self.owner = owner
        self.request_id = request_id
        super().__init__(
            discord.ui.Button(
                label="Spend retraining DT",
                style=discord.ButtonStyle.primary,
                custom_id=f"retrainpay:{owner}:{request_id.hex}",
            )
        )

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str]
    ) -> RetrainingPaymentButton:
        """Restore the payment target after a restart."""
        return cls(int(match["owner"]), UUID(hex=match["request"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        """Charge only the request owner and record the result in the ledger."""
        if not campaign_access.is_campaign_guild(interaction.guild_id) or interaction.user.id != self.owner:
            await interaction.response.send_message("Only the requesting player can spend this DT.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.spend(
                    session, discord_id=self.owner, days=None, interaction_id=interaction.id, project_id=self.request_id
                )
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        if project is None:
            await interaction.followup.send("This retraining payment was already recorded.")
            return
        interaction.client.dispatch("campaign_work_added")
        if interaction.message is not None:
            try:
                await interaction.message.edit(view=None)
            except discord.HTTPException as exc:
                log.warning("Retraining payment button update failed ({})", exc.status)
        await interaction.followup.send("Retraining DT recorded. Apply the approved change in Foundry.")


class RetrainingApprovalModal(discord.ui.Modal, title="Approve retraining"):
    """Collect an alternative DT cost for a specific retraining request."""

    cost = discord.ui.TextInput(label="DT cost", default=str(retraining.DEFAULT_COST), max_length=10)

    def __init__(self, owner: int, request_id: UUID) -> None:
        super().__init__(timeout=300)
        self.owner = owner
        self.request_id = request_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        """Approve the request with the GM's selected cost."""
        if not campaign_access.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        try:
            cost = int(self.cost.value)
        except ValueError:
            await interaction.response.send_message("Enter a positive whole number for the DT cost.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await retraining.review(
                    session,
                    guild_id=interaction.guild_id,
                    role_ids=roles(interaction.user),
                    player_id=self.owner,
                    request_code=self.request_id.hex,
                    cost=cost,
                    reviewer_id=interaction.user.id,
                )
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        interaction.client.dispatch("campaign_work_added")
        message = f"Retraining approved for <@{self.owner}> at {project.days_required} DT."
        await update_request_message(
            interaction,
            message,
            owner=self.owner,
            request_id=self.request_id,
            channel_id=project.request_channel_id,
            message_id=project.request_message_id,
        )
        await interaction.followup.send(message, allowed_mentions=discord.AllowedMentions.none())


def approval_view(kind: str, owner: int, request_id: UUID) -> discord.ui.View:
    """Build a persistent approval view for either request message."""
    view = discord.ui.View(timeout=None)
    view.add_item(ApprovalButton(kind, owner, request_id))
    if kind == "retrain":
        view.add_item(ApprovalButton("retraincost", owner, request_id))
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
        if not isinstance(channel, (discord.TextChannel, discord.ForumChannel)):
            log.warning("Approval channel must be a Discord text or forum channel")
            return False
        async with _thread_lock:
            thread = next((item for item in channel.threads if item.name == "Approvals"), None)
            if thread is None:
                async for archived in channel.archived_threads(limit=None):
                    if archived.name == "Approvals":
                        thread = await archived.edit(archived=False)
                        break
            if thread is None:
                if isinstance(channel, discord.ForumChannel):
                    post = await channel.create_thread(
                        name="Approvals",
                        content="GM approval requests are posted here.",
                        reason="Campaign approval requests",
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    thread = post.thread
                else:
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
    bot.add_dynamic_items(ApprovalButton, RetrainingPaymentButton)
