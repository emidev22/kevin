"""Check approval permissions and long character skill displays."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import discord
import pytest

from src.views.discord import approvals
from src.views.discord.approvals import ApprovalButton
from src.views.discord.cogs.character_statistics import skill_pages


@pytest.mark.asyncio
async def test_approval_button_rejects_non_gm(monkeypatch):
    monkeypatch.setattr("src.views.discord.approvals.campaign_access.can_review", lambda *_: False)
    interaction = MagicMock(guild_id=1)
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    await ApprovalButton("retrain", 2, uuid4()).callback(interaction)
    interaction.response.send_message.assert_awaited_once_with("GM access required.")
    interaction.response.defer.assert_not_awaited()


@pytest.mark.asyncio
async def test_retraining_payment_button_rejects_other_player(monkeypatch):
    monkeypatch.setattr(approvals.settings, "DISCORD_GUILD_ID", 1)
    interaction = MagicMock(guild_id=1, user=SimpleNamespace(id=99))
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    await approvals.RetrainingPaymentButton(2, uuid4()).callback(interaction)
    interaction.response.send_message.assert_awaited_once_with("Only the requesting player can spend this DT.")
    interaction.response.defer.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("channel_type", [discord.ForumChannel, discord.TextChannel])
async def test_approval_notification_creates_and_reuses_thread(monkeypatch, channel_type):
    channel = MagicMock(spec=channel_type)
    channel.threads = []
    channel.archived_threads.return_value.__aiter__.return_value = []
    thread = MagicMock(spec=discord.Thread)
    thread.name = "Approvals"
    thread.send = AsyncMock()
    channel.create_thread = AsyncMock(
        return_value=SimpleNamespace(thread=thread) if channel_type is discord.ForumChannel else thread
    )
    guild = MagicMock(spec=discord.Guild)
    guild.get_channel.return_value = channel
    interaction = MagicMock(guild=guild, user=SimpleNamespace(id=7))
    monkeypatch.setattr(approvals.settings, "DISCORD_APPROVAL_CHANNEL_ID", 42)
    request = SimpleNamespace(jump_url="https://discord.test/request")
    request_id = uuid4()

    assert await approvals.notify_gms(interaction, request, "retrain", request_id, "Request")
    channel.threads = [thread]
    assert await approvals.notify_gms(interaction, request, "retrain", request_id, "Request")
    channel.create_thread.assert_awaited_once()
    assert thread.send.await_count == 2
    assert request.jump_url in thread.send.await_args.args[0]
    assert isinstance(thread.send.await_args.kwargs["view"].children[0], ApprovalButton)


def test_skill_pages_keep_all_skills_and_modifier_details():
    skills = {}
    for index in range(90):
        modifier = SimpleNamespace(
            label=f"Bonus {index}", value=2, type="item", source=None, enabled=True, ignored=False
        )
        skills[str(index)] = SimpleNamespace(label=f"Lore {index}", rank=2, modifier=7, modifiers=[modifier])
    snapshot = SimpleNamespace(statistics=SimpleNamespace(skills=skills))
    pages = skill_pages(snapshot)
    assert len(pages) > 1
    assert all(len(page) <= 1700 for page in pages)
    assert all(page.count("**") % 2 == 0 for page in pages)
    combined = "".join(pages)
    assert all(f"Lore {index}" in combined and f"Bonus {index}" in combined for index in range(90))
    assert "Expert" in combined and "+7" in combined


@pytest.mark.asyncio
async def test_approval_from_gm_thread_updates_request_and_notifies_player():
    request_channel = MagicMock(spec=discord.TextChannel)
    request_channel.send = AsyncMock()
    original = SimpleNamespace(
        content="**Pending** · Retrain\nAwaiting GM approval.",
        edit=AsyncMock(),
        channel=request_channel,
    )
    request_channel.fetch_message = AsyncMock(return_value=original)
    gm_message = SimpleNamespace(
        content="**Retraining approval requested** · <@7>\nhttps://discord.com/channels/1/2/3", edit=AsyncMock()
    )
    guild = MagicMock(spec=discord.Guild, id=1)
    guild.get_channel_or_thread.return_value = request_channel
    interaction = SimpleNamespace(message=gm_message, guild=guild, guild_id=1)
    request_id = uuid4()
    await approvals.update_request_message(interaction, "Approved", owner=7, request_id=request_id)
    assert "**Approved**" in original.edit.await_args.kwargs["content"]
    assert "Awaiting GM approval" not in original.edit.await_args.kwargs["content"]
    gm_message.edit.assert_awaited_once()
    assert "<@7>" in request_channel.send.await_args.args[0]
    assert isinstance(request_channel.send.await_args.kwargs["view"].children[0], approvals.RetrainingPaymentButton)


@pytest.mark.asyncio
async def test_failed_edit_with_embedded_link_still_notifies_player():
    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock()
    message = SimpleNamespace(
        id=3,
        channel=channel,
        content="**Pending** · see https://discord.com/channels/1/8/9\nAwaiting GM approval.",
        edit=AsyncMock(side_effect=discord.HTTPException(SimpleNamespace(status=403, reason="Forbidden"), "Denied")),
    )
    interaction = SimpleNamespace(message=message, guild_id=1)
    await approvals.update_request_message(
        interaction, "Approved", owner=7, request_id=uuid4(), channel_id=2, message_id=3
    )
    message.edit.assert_awaited_once()
    channel.send.assert_awaited_once()
    assert "/dt spend" not in channel.send.await_args.args[0]
