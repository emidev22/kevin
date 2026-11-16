"""Application startup seeding."""

from typing import TYPE_CHECKING

from sqlmodel import select

from src.models.cohort import Cohort

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


async def ensure_default_cohort(session: AsyncSession) -> Cohort:
    """Create the default Vanguard cohort if it does not exist."""
    statement = select(Cohort).where(Cohort.name == "Vanguard")
    cohort = (await session.exec(statement)).first()
    if cohort is not None:
        return cohort

    cohort = Cohort(name="Vanguard")
    session.add(cohort)
    await session.commit()
    return cohort
