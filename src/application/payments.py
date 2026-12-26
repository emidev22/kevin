"""Settle confirmed inventory payouts once the balance can accept them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import case, func
from sqlmodel import col, select

from src.application import ledger
from src.application.campaign_access import lock_member
from src.models.character import Character
from src.models.transaction import LedgerTransaction, PendingPayment, ResourceType, TransactionType

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


def credit(session: AsyncSession, character: Character, entry: LedgerTransaction) -> None:
    """Stage the payment or record the obligation in the delivery transaction."""
    total = ledger.balance(character, entry.resource) + entry.amount
    if total <= ledger.MAX_BALANCE:
        setattr(character, entry.resource.value, total)
        session.add(entry)
        return
    session.add(
        PendingPayment(
            character_id=character.id,
            resource=entry.resource,
            amount=entry.amount,
            transaction_type=entry.transaction_type,
            description=entry.description,
            user_notes=entry.user_notes,
            authorizer_discord_id=entry.authorizer_discord_id,
            interaction_id=entry.interaction_id,
        )
    )
    session.add(
        LedgerTransaction(
            character_id=character.id,
            resource=entry.resource,
            amount=0,
            transaction_type=TransactionType.ACTIVITY,
            authorizer_discord_id=entry.authorizer_discord_id,
            description=f"{entry.description} · {entry.amount:,} {entry.resource.value} pending",
            user_notes="Spend enough to make room. Kevin will apply this payment automatically.",
        )
    )


async def pending_amount(session: AsyncSession, character_id: UUID, resource: ResourceType) -> int:
    """Show outstanding payments separately from spendable funds."""
    query = select(func.sum(col(PendingPayment.amount))).where(
        PendingPayment.character_id == character_id, PendingPayment.resource == resource
    )
    return (await session.exec(query)).one() or 0


async def payable(session: AsyncSession) -> list[UUID]:
    """Keep the clock idle while all outstanding payments exceed available room."""
    balance = case(
        (col(PendingPayment.resource) == ResourceType.CREDITS, col(Character.credits)),
        (col(PendingPayment.resource) == ResourceType.DOWNTIME, col(Character.downtime)),
        else_=col(Character.upbs),
    )
    query = (
        select(PendingPayment.id)
        .join(Character, col(Character.id) == col(PendingPayment.character_id))
        .where(col(PendingPayment.amount) <= ledger.MAX_BALANCE - balance)
        .order_by(col(PendingPayment.created_at))
        .limit(10)
    )
    return list((await session.exec(query)).all())


async def apply(session: AsyncSession, payment_id: UUID) -> None:
    """Recheck the balance under the owner's lock and consume a payment once."""
    query = select(PendingPayment).where(PendingPayment.id == payment_id).with_for_update(skip_locked=True)
    payment = (await session.exec(query)).first()
    if payment is None:
        return
    await lock_member(session, payment.authorizer_discord_id)
    character = await session.get(Character, payment.character_id)
    assert character is not None
    total = ledger.balance(character, payment.resource) + payment.amount
    if total > ledger.MAX_BALANCE:
        return
    setattr(character, payment.resource.value, total)
    session.add(
        LedgerTransaction(
            character_id=character.id,
            resource=payment.resource,
            amount=payment.amount,
            transaction_type=payment.transaction_type,
            description=payment.description,
            user_notes=payment.user_notes,
            authorizer_discord_id=payment.authorizer_discord_id,
            interaction_id=payment.interaction_id,
        )
    )
    await session.delete(payment)
    await session.commit()
