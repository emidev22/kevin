"""Database seeding controller for baseline campaign state."""

from typing import TYPE_CHECKING

from sqlmodel import select

from src.models.cohort import Cohort
from src.models.turn import Turn, TurnStatus
from src.utils.logging import log

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


async def seed_initial_campaign_data(session: AsyncSession) -> None:
    """Idempotently seeds Turn 1 and the initial Vanguard Cohort if missing."""
    # 1. Seed Default Cohort (Level 5)
    cohort_stmt = select(Cohort).where(Cohort.name == "Vanguard")
    existing_cohort = (await session.exec(cohort_stmt)).first()

    if not existing_cohort:
        vanguard = Cohort(
            name="Vanguard",
            level=1,
            description="Primary operative tier for the Spacemarch flotilla.",
        )
        session.add(vanguard)
        log.info("🌱 Seeded initial cohort: 'Vanguard' (Level 1)")

    # 2. Seed Initial Turn (Turn 1: Intake)
    turn_stmt = select(Turn).where(Turn.number == 1)
    existing_turn = (await session.exec(turn_stmt)).first()

    if not existing_turn:
        turn_one = Turn(
            number=1,
            title="Turn 1: Deployment",
            status=TurnStatus.INTAKE,
            coordinator_notes="Initial deployment turn for campaign initialization.",
        )
        session.add(turn_one)
        log.info("🌱 Seeded initial turn: Turn 1 (Status: Intake)")

    await session.commit()
