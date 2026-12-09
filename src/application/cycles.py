"""Cycle lifecycle operations, independent of Discord publication."""

import re
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlmodel import col, select, text

from src.models.cohort import Cohort
from src.models.cycle import Cycle, CycleInterest, CycleStatus
from src.models.player import Player

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

CYCLE_LOCK_KEY = 71492411


class CycleError(ValueError):
    """A cycle operation cannot be performed."""


def parse_date(value: str, *, timezone: str, today: date | None = None) -> date:
    """Resolve dd-mm to its next occurrence, or use an explicit four-digit year."""
    match = re.fullmatch(r"(\d{1,2})-(\d{1,2})(?:-(\d{4}))?", value.strip())
    if match is None:
        raise ValueError("Enter a date as dd-mm or dd-mm-yyyy, such as 7-1-2026.")
    day, month = int(match.group(1)), int(match.group(2))
    if match.group(3) is not None:
        try:
            return date(int(match.group(3)), month, day)
        except ValueError as exc:
            raise ValueError("Enter a valid date, such as 7-1-2026.") from exc
    today = today or datetime.now(ZoneInfo(timezone)).date()
    for year in range(today.year, min(today.year + 9, 10000)):
        try:
            result = date(year, month, day)
        except ValueError:
            continue
        if result >= today:
            return result
    raise ValueError("Enter a valid day and month, such as 13-01.")


async def lock_cycle_changes(session: AsyncSession) -> None:
    """Serialize cycle lifecycle and participation changes across processes."""
    await session.exec(  # pyright: ignore[reportCallIssue, reportArgumentType]
        text("SELECT pg_advisory_xact_lock(:key)"),  # pyright: ignore[reportArgumentType]
        params={"key": CYCLE_LOCK_KEY},
    )


async def interest_counts(session: AsyncSession, cycle_id: UUID) -> list[tuple[str, int]]:
    """Count interested players in every cohort, including empty cohorts."""
    return list(
        (
            await session.exec(
                select(col(Cohort.name), func.count(col(CycleInterest.id)))
                .outerjoin(Player, col(Player.cohort_id) == col(Cohort.id))
                .outerjoin(
                    CycleInterest,
                    (col(CycleInterest.player_id) == col(Player.id)) & (col(CycleInterest.cycle_id) == cycle_id),
                )
                .group_by(col(Cohort.id), col(Cohort.name))
                .order_by(col(Cohort.name))
            )
        ).all()
    )


async def toggle_interest(session: AsyncSession, *, message_id: int, discord_id: int) -> str:
    """Toggle a registered player's interest if the announcement is still current."""
    await lock_cycle_changes(session)
    cycle = await current(session)
    if cycle is None or cycle.announcement_id != message_id:
        raise CycleError("This cycle is no longer open.")
    player = (await session.exec(select(Player).where(Player.discord_id == discord_id))).first()
    if player is None:
        raise CycleError("Register as a player before expressing interest.")
    entry = (
        await session.exec(
            select(CycleInterest).where(CycleInterest.cycle_id == cycle.id, CycleInterest.player_id == player.id)
        )
    ).first()
    if entry:
        await session.delete(entry)
        message = "Your participation interest was removed."
    else:
        session.add(CycleInterest(cycle_id=cycle.id, player_id=player.id))
        message = "Your participation interest was recorded."
    await session.commit()
    return message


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
    await lock_cycle_changes(session)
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
    await lock_cycle_changes(session)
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
    await lock_cycle_changes(session)
    cycle = await current(session)
    if cycle is None:
        raise CycleError("There is no open cycle.")
    if cycle.end_date is None or end <= cycle.end_date:
        raise CycleError("The new deadline must be later than the current deadline.")
    cycle.end_date = end
    session.add(cycle)
    await session.commit()
    return cycle
