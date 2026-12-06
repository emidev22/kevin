"""Cycle lifecycle operations, independent of Discord publication."""

from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import func
from sqlmodel import select, text

from src.models.cycle import Cycle, CycleStatus

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


class CycleError(ValueError):
    """A cycle operation cannot be performed."""


async def current(session: AsyncSession) -> Cycle | None:
    """Return the unclosed cycle, if one exists."""
    return (await session.exec(select(Cycle).where(Cycle.status != CycleStatus.COMPLETED))).first()


async def open_cycle(
    session: AsyncSession, *, title: str, start: date, end: date, directive: str | None, rules: str | None
) -> Cycle:
    """Open a sequential cycle, serializing concurrent lifecycle changes."""
    title = title.strip()
    if not title:
        raise CycleError("Enter a cycle name.")
    if end < start:
        raise CycleError("The end date must be on or after the start date.")
    await session.exec(text("SELECT pg_advisory_xact_lock(71492411)"))
    if await current(session):
        raise CycleError("A cycle is already open. Close it before opening another.")
    number = (await session.exec(select(func.coalesce(func.max(Cycle.number), 0)))).one() + 1
    cycle = Cycle(
        number=number,
        title=title,
        status=CycleStatus.ACTIVE,
        start_date=start,
        end_date=end,
        coordinator_notes=directive,
        rules=rules,
    )
    session.add(cycle)
    await session.commit()
    await session.refresh(cycle)
    return cycle


async def close_cycle(session: AsyncSession) -> Cycle:
    """Close the current cycle without altering missions or resource balances."""
    await session.exec(text("SELECT pg_advisory_xact_lock(71492411)"))
    cycle = await current(session)
    if cycle is None:
        raise CycleError("There is no open cycle.")
    cycle.status = CycleStatus.COMPLETED
    cycle.ended_at = datetime.now(UTC)
    session.add(cycle)
    await session.commit()
    return cycle


async def extend_cycle(session: AsyncSession, end: date) -> Cycle:
    """Extend the current cycle's deadline."""
    await session.exec(text("SELECT pg_advisory_xact_lock(71492411)"))
    cycle = await current(session)
    if cycle is None:
        raise CycleError("There is no open cycle.")
    if cycle.end_date is None or end <= cycle.end_date:
        raise CycleError("The new deadline must be later than the current deadline.")
    cycle.end_date = end
    session.add(cycle)
    await session.commit()
    return cycle
