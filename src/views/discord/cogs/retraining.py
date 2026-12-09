"""Presentation of downtime retraining requests."""

import discord

from src.application import ledger, retraining
from src.config import settings
from src.database import async_session_maker
from src.models.retraining import RetrainingProject
from src.views.discord.approvals import approval_view, notify_gms


async def request_retraining(interaction: discord.Interaction, change: str) -> None:
    """Record a request and publish its GM approval controls."""
    if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
        await interaction.response.send_message("Use this command in the campaign server.")
        return
    await interaction.response.defer()
    try:
        async with async_session_maker() as session:
            project = await retraining.request(session, interaction.user.id, change)
    except ledger.LedgerError as exc:
        await interaction.followup.send(str(exc))
        return
    interaction.client.dispatch("campaign_work_added")
    description = discord.utils.escape_mentions(discord.utils.escape_markdown(project.change))
    message = await interaction.followup.send(
        f"**Pending** · {description}\nCost: **{project.days_required} DT**\nAwaiting GM approval.",
        view=approval_view("retrain", interaction.user.id, project.id),
        allowed_mentions=discord.AllowedMentions.none(),
        wait=True,
    )
    async with async_session_maker() as session:
        saved = await session.get(RetrainingProject, project.id)
        if saved is not None:
            saved.request_channel_id = message.channel.id
            saved.request_message_id = message.id
            await session.commit()
    if not await notify_gms(interaction, message, "retrain", project.id, "Retraining approval requested"):
        await interaction.followup.send(
            "The GM approval notification could not be posted. A GM can approve using the button above."
        )
