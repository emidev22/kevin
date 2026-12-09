"""Exercise Discord ledger creation, receipts, and recovery."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import discord
import pytest

from src.models.character import Character
from src.models.cohort import Cohort
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType
from src.views.discord import character_ledgers as ledgers
from src.views.discord.cogs import info, registration, resources, status


async def messages(*items):
    for item in items:
        yield item


@pytest.fixture
def ledger_environment(monkeypatch):
    character = Character(player_id=uuid4(), cohort_id=uuid4(), name="Pilot")
    guild = MagicMock(spec=discord.Guild, id=1)
    guild.me.id = 7
    member = MagicMock(spec=discord.Member, id=2, guild=guild)
    forum = MagicMock(spec=discord.ForumChannel, id=3, guild=guild)
    thread = MagicMock(spec=discord.Thread, id=4, parent_id=forum.id, archived=False, jump_url="https://ledger.test")
    thread.name = character.name
    thread.edit = AsyncMock(return_value=thread)
    starter = SimpleNamespace(edit=AsyncMock(), author=guild.me, embeds=[])
    thread.fetch_message = AsyncMock(return_value=starter)
    thread.send = AsyncMock(return_value=SimpleNamespace(id=5))
    thread.history = MagicMock(side_effect=lambda **_: messages())
    thread.add_user = AsyncMock()
    forum.create_thread = AsyncMock(return_value=SimpleNamespace(thread=thread))
    forum.archived_threads = MagicMock(side_effect=lambda **_: messages())
    guild.active_threads = AsyncMock(return_value=[])
    guild.get_channel.return_value = forum
    guild.get_thread.return_value = thread
    guild.get_member.return_value = member
    session = MagicMock(commit=AsyncMock(), get=AsyncMock(return_value=character))
    session.begin_nested.return_value.__aenter__ = AsyncMock()
    session.begin_nested.return_value.__aexit__ = AsyncMock(return_value=False)
    entries = []
    session.add.side_effect = entries.append

    @asynccontextmanager
    async def session_maker():
        yield session

    monkeypatch.setattr(ledgers.settings, "DISCORD_LEDGER_FORUM_ID", forum.id)
    monkeypatch.setattr(ledgers.settings, "DISCORD_GUILD_ID", guild.id)
    for module in (ledgers, resources, registration, info):
        monkeypatch.setattr(module, "async_session_maker", session_maker)
    monkeypatch.setattr(ledgers, "lock_member", AsyncMock())
    monkeypatch.setattr(resources.ledger, "lock_member", AsyncMock())
    monkeypatch.setattr(ledgers.PlayerService, "get_by_discord_id", AsyncMock(return_value=SimpleNamespace(id=1)))
    monkeypatch.setattr(ledgers.PlayerService, "get_active_character", AsyncMock(return_value=character))
    return SimpleNamespace(
        character=character,
        guild=guild,
        member=member,
        forum=forum,
        thread=thread,
        starter=starter,
        session=session,
        entries=entries,
    )


@pytest.mark.asyncio
async def test_registration_creates_one_ledger_and_gain_updates_it(ledger_environment, monkeypatch):
    env = ledger_environment
    register = AsyncMock(return_value=env.character)
    monkeypatch.setattr(registration.onboarding, "register_character", register)
    interaction = MagicMock(id=6, guild_id=env.guild.id, user=env.member)
    interaction.client.user.id = 7
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await registration.RegistrationCog.character.callback(registration.RegistrationCog(), interaction, "Pilot")
    register.assert_awaited_once()
    env.forum.create_thread.assert_awaited_once()
    assert env.forum.create_thread.call_args.kwargs["name"] == env.character.name
    assert env.forum.create_thread.call_args.kwargs["content"] == ledgers.balance_summary(env.character)
    env.thread.add_user.assert_awaited_once_with(env.member)
    assert env.character.ledger_thread_id == env.thread.id
    assert env.thread.jump_url in interaction.followup.send.call_args.args[0]

    not_recorded = MagicMock(first=lambda: None)
    pending = MagicMock(all=lambda: env.entries)
    complete = MagicMock(all=lambda: [])
    env.session.exec = AsyncMock(side_effect=[not_recorded, pending, complete, complete, complete])
    group = resources.resource_group("credits", ResourceType.CREDITS)
    await group.get_command("gain").callback(interaction, 25, "Ledger check")
    assert env.character.credits == 25
    assert env.entries[0].ledger_message_id == 5
    receipt = env.thread.send.call_args.kwargs["embed"]
    assert "**+25 credits**" in receipt.description
    assert "Ledger check" in receipt.description
    assert "**Credits** 25" in env.starter.edit.call_args.kwargs["content"]

    await group.get_command("sync").callback(interaction)
    env.thread.send.assert_awaited_once()
    env.forum.create_thread.assert_awaited_once()


@pytest.mark.asyncio
async def test_status_acknowledges_and_links_the_character_ledger(ledger_environment):
    env = ledger_environment
    env.character.cohort = Cohort(name="Vanguard")
    env.character.ledger_thread_id = env.thread.id
    ledgers.PlayerService.get_by_discord_id.return_value.player_name = "Player"
    interaction = MagicMock(guild_id=env.guild.id, user=env.member)
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await status.StatusCog.status.callback(status.StatusCog(), interaction)

    interaction.response.defer.assert_awaited_once()
    embed = interaction.followup.send.call_args.kwargs["embed"]
    assert embed.title == "Pilot"
    assert any(field.name == "Ledger" and f"/{env.guild.id}/{env.thread.id}" in field.value for field in embed.fields)


@pytest.mark.asyncio
@pytest.mark.parametrize("existing", [None, "legacy", "marked"])
async def test_retry_provisions_ledger_without_any_transactions(ledger_environment, existing):
    env = ledger_environment
    unrelated = MagicMock(spec=discord.Thread, name=env.character.name, parent_id=env.forum.id, id=10)
    unrelated.name = env.character.name
    unrelated.fetch_message = AsyncMock(
        return_value=SimpleNamespace(author=env.guild.me, embeds=[ledgers.ledger_marker(uuid4())])
    )
    env.guild.active_threads.return_value = [unrelated]
    if existing == "legacy":
        env.thread.name = f"{env.character.name} · {env.character.id}"
    if existing:
        env.starter.embeds = [ledgers.ledger_marker(env.character.id)]
        env.guild.active_threads.return_value.append(env.thread)
    env.session.exec = AsyncMock(
        side_effect=[MagicMock(first=lambda: None), MagicMock(all=lambda: []), MagicMock(all=lambda: [])]
    )

    await ledgers.retry_character_ledger(env.guild, 7, env.character.id, env.member.id, datetime.now(UTC))

    assert env.character.ledger_thread_id == env.thread.id
    assert env.forum.create_thread.await_count == int(existing is None)
    if existing == "legacy":
        env.thread.edit.assert_awaited_once_with(name=env.character.name)
    env.thread.add_user.assert_awaited_once_with(env.member)
    assert "**Credits** 0" in env.starter.edit.call_args.kwargs["content"]
    env.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_retry_recovers_sent_receipt_without_another_post(ledger_environment):
    env = ledger_environment
    env.character.ledger_thread_id = env.thread.id
    entry_id = uuid4()
    entry = SimpleNamespace(id=entry_id, ledger_message_id=None, created_at=datetime.now(UTC))
    env.session.exec = AsyncMock(
        side_effect=[MagicMock(first=lambda: entry_id), MagicMock(all=lambda: [entry]), MagicMock(all=lambda: [])]
    )
    embed = discord.Embed().set_footer(text=f"Ledger receipt {entry.id}")
    existing = SimpleNamespace(id=8, author=SimpleNamespace(id=7), embeds=[embed])
    env.thread.history.side_effect = lambda **_: messages(existing)

    await ledgers.retry_character_ledger(env.guild, 7, env.character.id, env.member.id, datetime.now(UTC))

    assert entry.ledger_message_id == existing.id
    env.thread.send.assert_not_awaited()
    env.starter.edit.assert_awaited_once()


@pytest.mark.asyncio
async def test_pending_retraining_appears_in_ledger_with_activity_receipt(ledger_environment):
    env = ledger_environment
    entry = LedgerTransaction(
        character_id=env.character.id,
        resource=ResourceType.DOWNTIME,
        amount=0,
        transaction_type=TransactionType.ACTIVITY,
        description="Retraining requested",
        user_notes="Change a feat",
        authorizer_discord_id=env.member.id,
    )
    project = SimpleNamespace(change="Change a feat")
    env.session.exec = AsyncMock(side_effect=[MagicMock(all=lambda: [entry]), MagicMock(all=lambda: [project])])

    await ledgers.publish_resource_receipts(env.session, env.character, env.thread, 7)

    assert "Pending approval" in env.starter.edit.await_args.kwargs["content"]
    assert "Change a feat" in env.starter.edit.await_args.kwargs["content"]
    receipt = env.thread.send.await_args.kwargs["embed"].description
    assert "Retraining requested" in receipt
    assert "+0" not in receipt
