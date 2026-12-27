"""Mission publication and atomic player signup changes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal
from uuid import UUID

from sqlmodel import col, select

from src.application import cycles, ledger
from src.models.cycle import Cycle, CycleStatus
from src.models.mission import Mission, MissionSlot
from src.models.player import Player
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

Action = Literal["join", "leave", "switch"]


class MissionError(ValueError):
    """A mission request cannot be completed."""


async def resolve_id(session: AsyncSession, mission_id: str | None, channel_id: int | None) -> UUID:
    """Use an explicit mission ID or the current discussion's saved thread ID."""
    if mission_id is not None:
        try:
            return UUID(mission_id.strip())
        except ValueError as exc:
            raise MissionError("Enter a valid mission ID.") from exc
    if channel_id is not None:
        query = select(Mission.id).where(Mission.thread_id == channel_id)
        target = (await session.exec(query)).one_or_none()
        if target is not None:
            return target
    raise MissionError("Run this command in a mission thread or provide a mission ID.")


async def create(session: AsyncSession, *, title: str, hook: str, cohort: str, capacity: int, gm_id: int) -> Mission:
    """Save the mission before trying to publish it on Discord."""
    await cycles.lock_cycle_changes(session)
    cycle = await cycles.current(session)
    if cycle is None or cycle.status != CycleStatus.ACTIVE:
        raise MissionError("Open a cycle before publishing a mission.")
    group = await CohortService.get_cohort_by_name(session, cohort.strip())
    if group is None:
        raise MissionError("Choose an existing cohort.")
    if not title.strip() or not hook.strip() or not 1 <= capacity <= 25:
        raise MissionError("Enter a title, a hook and a capacity of 1 to 25.")
    mission = Mission(
        cycle_id=cycle.id,
        cohort_id=group.id,
        title=title.strip(),
        hook=hook.strip(),
        capacity=capacity,
        gm_discord_id=gm_id,
    )
    session.add(mission)
    await session.commit()
    return mission


async def roster(session: AsyncSession, mission_id: UUID) -> list[int]:
    """Return Discord IDs in signup order."""
    query = (
        select(Player.discord_id)
        .join(MissionSlot, col(MissionSlot.player_id) == col(Player.id))
        .where(MissionSlot.mission_id == mission_id)
        .order_by(col(MissionSlot.created_at))
    )
    return list((await session.exec(query)).all())


async def signup(session: AsyncSession, message_id: int, discord_id: int, action: Action) -> tuple[UUID, UUID | None]:
    """Check the destination before moving a slot, under the cycle lifecycle lock."""
    await cycles.lock_cycle_changes(session)
    mission = (await session.exec(select(Mission).where(Mission.announcement_id == message_id))).first()
    if mission is None or mission.cancelled:
        raise MissionError("This mission is unavailable.")
    cycle = await session.get(Cycle, mission.cycle_id)
    if cycle is None or cycle.status != CycleStatus.ACTIVE:
        raise MissionError("Signups for this cycle are closed.")
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if player is None:
        raise MissionError("Register as a player first.")
    slot = (
        await session.exec(
            select(MissionSlot).where(MissionSlot.cycle_id == mission.cycle_id, MissionSlot.player_id == player.id)
        )
    ).first()
    previous = None
    if action == "leave":
        if slot is None or slot.mission_id != mission.id:
            raise MissionError("You are not on this roster.")
        await session.delete(slot)
    else:
        if slot and slot.mission_id == mission.id:
            raise MissionError("You already have a slot here.")
        if slot and action == "join":
            raise MissionError("You already have a mission this cycle. Use Switch to move here.")
        if slot is None and action == "switch":
            raise MissionError("Use Join for your first mission this cycle.")
        character = await ledger.active_character(session, discord_id)
        if character.cohort_id != mission.cohort_id:
            raise MissionError("Your active character must belong to this mission's cohort.")
        if len(await roster(session, mission.id)) >= mission.capacity:
            raise MissionError("This mission is full.")
        if slot:
            previous = slot.mission_id
            slot.mission_id = mission.id
        else:
            session.add(MissionSlot(mission_id=mission.id, cycle_id=mission.cycle_id, player_id=player.id))
    await session.commit()
    return mission.id, previous


async def cancel(session: AsyncSession, mission_id: UUID, gm_id: int) -> None:
    """Release player slots when the assigned GM cancels a mission."""
    await cycles.lock_cycle_changes(session)
    mission = await session.get(Mission, mission_id)
    if mission is None or mission.gm_discord_id != gm_id:
        raise MissionError("Only the assigned GM can cancel this mission.")
    mission.cancelled = True
    slots = await session.exec(select(MissionSlot).where(MissionSlot.mission_id == mission_id))
    for slot in slots:
        await session.delete(slot)
    await session.commit()
