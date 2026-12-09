"""Atomic character resource accounting independent of Discord and Foundry."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlmodel import select

from src.application.campaign_access import can_review, lock_member
from src.config import settings
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.models.character import Character

MAX_BALANCE = 2**31 - 1


class LedgerError(ValueError):
    """A ledger operation rejected without changing balances."""


def authorize(guild_id: int | None, role_ids: set[int], author_id: int, owner_id: int) -> None:
    """Allow self-service and authorized GM targeting in the campaign guild."""
    if guild_id is None or guild_id != settings.DISCORD_GUILD_ID:
        raise LedgerError("Use this command in the campaign server.")
    if author_id != owner_id and not can_review(guild_id, role_ids):
        raise LedgerError("Only GMs can target another player.")


async def active_character(session: AsyncSession, discord_id: int) -> Character:
    """Resolve a registered player's active Kevin character."""
    player = await PlayerService.get_by_discord_id(session, discord_id)
    character = await PlayerService.get_active_character(session, player.id) if player else None
    if character is None:
        raise LedgerError("That player has no active campaign character.")
    return character


async def recent_transactions(
    session: AsyncSession, character_id: UUID, resource: ResourceType, *, limit: int = 5
) -> list[LedgerTransaction]:
    """Return recent transactions for one character and resource."""
    result = await session.exec(
        select(LedgerTransaction)
        .where(LedgerTransaction.character_id == character_id, LedgerTransaction.resource == resource)
        .order_by(LedgerTransaction.created_at.desc(), LedgerTransaction.id.desc())
        .limit(limit)
    )
    return list(result.all())


def balance(character: Character, resource: ResourceType) -> int:
    """Return a balance from the character's resource columns."""
    return getattr(character, resource.value)


def balance_summary(character: Character) -> str:
    """Render the shared forum opening summary."""
    return (
        f"## Character ledger\nCredits: {character.credits:,}\n"
        f"Downtime: {character.downtime:,}\nUPBs: {character.upbs:,}"
    )


async def interaction_recorded(session: AsyncSession, interaction_id: int) -> bool:
    """Check whether a Discord interaction has already written to the ledger."""
    existing = await session.exec(
        select(LedgerTransaction.id).where(LedgerTransaction.interaction_id == interaction_id).limit(1)
    )
    return existing.first() is not None


async def transact(
    session: AsyncSession,
    *,
    resource: ResourceType,
    kind: TransactionType,
    amount: int,
    interaction_id: int,
    author_id: int,
    owner_id: int,
    guild_id: int | None,
    role_ids: set[int],
    comment: str | None = None,
    recipient_id: int | None = None,
) -> bool:
    """Apply one Discord interaction once, locking participants in a consistent order."""
    authorize(guild_id, role_ids, author_id, owner_id)
    if not 1 <= amount <= MAX_BALANCE:
        raise LedgerError("Enter a positive amount within the supported range.")
    if kind is TransactionType.TRANSFER:
        if resource is ResourceType.DOWNTIME or recipient_id is None or recipient_id == owner_id:
            raise LedgerError("Transfers require a different recipient and a transferable resource.")
    elif kind not in (TransactionType.GAIN, TransactionType.SPEND) or recipient_id is not None:
        raise LedgerError("Invalid ledger action.")

    for discord_id in sorted({owner_id} if recipient_id is None else {owner_id, recipient_id}):
        await lock_member(session, discord_id)
    if await interaction_recorded(session, interaction_id):
        return False

    owner = await active_character(session, owner_id)
    changes = [(owner, amount if kind is TransactionType.GAIN else -amount, kind.value.capitalize())]
    if recipient_id is not None:
        recipient = await active_character(session, recipient_id)
        changes = [
            (owner, -amount, f"Transfer to {recipient.name}"),
            (recipient, amount, f"Transfer from {owner.name}"),
        ]

    for character, delta, _ in changes:
        new_balance = balance(character, resource) + delta
        if not 0 <= new_balance <= MAX_BALANCE:
            raise LedgerError("Insufficient balance or resulting balance exceeds the supported range.")

    for character, delta, description in changes:
        setattr(character, resource.value, balance(character, resource) + delta)
        session.add(
            LedgerTransaction(
                character_id=character.id,
                resource=resource,
                amount=delta,
                transaction_type=kind,
                description=description,
                user_notes=comment,
                authorizer_discord_id=author_id,
                interaction_id=interaction_id,
            )
        )
    await session.commit()
    return True
