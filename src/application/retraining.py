"""Record retraining approvals and spend downtime against them."""

from typing import TYPE_CHECKING

from sqlmodel import col, select

from src.application import ledger
from src.application.campaign_access import can_review, lock_member
from src.models.retraining import RetrainingProject
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

DEFAULT_COST = 7


async def latest(session: AsyncSession, character_id: UUID, *, open_only: bool = False) -> RetrainingProject | None:
    """Find a character's latest request, optionally limited to open projects."""
    query = select(RetrainingProject).where(RetrainingProject.character_id == character_id)
    if open_only:
        query = query.where(RetrainingProject.status == "pending")
    return (await session.exec(query.order_by(col(RetrainingProject.created_at).desc()).limit(1))).first()


async def request(session: AsyncSession, discord_id: int, change: str) -> RetrainingProject:
    """Propose one change, with no resource spend until approval."""
    change = change.strip()
    if not 1 <= len(change) <= 300:
        raise ledger.LedgerError("Describe the change in 1 to 300 characters.")
    await lock_member(session, discord_id)
    character = await ledger.active_character(session, discord_id)
    if await latest(session, character.id, open_only=True):
        raise ledger.LedgerError("Your active character already has an open retraining request.")
    project = RetrainingProject(character_id=character.id, change=change, days_required=DEFAULT_COST)
    session.add(project)
    session.add(
        LedgerTransaction(
            character_id=character.id,
            amount=0,
            resource=ResourceType.DOWNTIME,
            transaction_type=TransactionType.ACTIVITY,
            description="Retraining requested",
            user_notes=change,
            authorizer_discord_id=discord_id,
        )
    )
    await session.commit()
    return project


async def review(
    session: AsyncSession,
    *,
    guild_id: int | None,
    role_ids: set[int],
    player_id: int,
    request_code: str,
    cost: int,
    reviewer_id: int | None = None,
) -> RetrainingProject:
    """Approve a pending project at the default or a GM-specified cost."""
    if not can_review(guild_id, role_ids):
        raise ledger.LedgerError("GM access required.")
    if not 1 <= cost <= ledger.MAX_BALANCE:
        raise ledger.LedgerError("Enter a positive DT cost within the supported range.")
    await lock_member(session, player_id)
    character = await ledger.active_character(session, player_id)
    project = await latest(session, character.id, open_only=True)
    if project is None or project.status != "pending":
        raise ledger.LedgerError("That character has no retraining request awaiting approval.")
    if request_code.strip().lower() not in (project.id.hex[:8], project.id.hex):
        raise ledger.LedgerError("That request code does not match the character's pending request.")
    project.days_required = cost
    project.status = "approved"
    session.add(
        LedgerTransaction(
            character_id=character.id,
            amount=0,
            resource=ResourceType.DOWNTIME,
            transaction_type=TransactionType.ACTIVITY,
            description=f"Retraining approved · {cost} DT",
            user_notes=project.change,
            authorizer_discord_id=reviewer_id if reviewer_id is not None else player_id,
        )
    )
    await session.commit()
    return project


async def spend(
    session: AsyncSession, *, discord_id: int, days: int | None, interaction_id: int, project_id: UUID | None = None
) -> RetrainingProject | None:
    """Apply downtime once and keep progress and the debit in one transaction."""
    await lock_member(session, discord_id)
    if await ledger.interaction_recorded(session, interaction_id):
        return None
    character = await ledger.active_character(session, discord_id)
    if project_id is not None:
        project = await session.get(RetrainingProject, project_id)
        if project is not None and project.character_id != character.id:
            project = None
    else:
        query = select(RetrainingProject).where(
            RetrainingProject.character_id == character.id, RetrainingProject.status == "approved"
        )
        project = (await session.exec(query.order_by(col(RetrainingProject.created_at).desc()).limit(1))).first()
    if project is None or project.status != "approved":
        raise ledger.LedgerError("You need an approved retraining request before spending downtime.")
    if days is None:
        days = project.days_required - project.days_spent
    spend_limit = min(project.days_required - project.days_spent, character.downtime)
    if spend_limit == 0:
        raise ledger.LedgerError("You have no downtime available.")
    if not 1 <= days <= spend_limit:
        raise ledger.LedgerError(f"Choose 1 to {spend_limit} DT.")
    character.downtime -= days
    project.days_spent += days
    if project.days_spent == project.days_required:
        project.status = "completed"
    session.add(
        LedgerTransaction(
            character_id=character.id,
            amount=-days,
            resource=ResourceType.DOWNTIME,
            transaction_type=TransactionType.DOWNTIME,
            description="Retraining",
            user_notes=f"{project.change}\nProgress: {project.days_spent}/{project.days_required} DT",
            authorizer_discord_id=discord_id,
            interaction_id=interaction_id,
        )
    )
    await session.commit()
    return project


async def cancel(session: AsyncSession, discord_id: int) -> RetrainingProject:
    """Close an open project and preserve its ledger history."""
    await lock_member(session, discord_id)
    character = await ledger.active_character(session, discord_id)
    project = await latest(session, character.id, open_only=True)
    if project is None:
        raise ledger.LedgerError("You have no open retraining request.")
    project.status = "cancelled"
    await session.commit()
    return project
