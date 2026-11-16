from unittest.mock import AsyncMock, MagicMock

import pytest

from src.application.seeder import ensure_default_cohort
from src.models.cohort import Cohort


@pytest.mark.asyncio
async def test_seeder_creates_vanguard_when_missing() -> None:
    result = MagicMock()
    result.first.return_value = None
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    cohort = await ensure_default_cohort(session)

    assert cohort.name == "Vanguard"
    session.add.assert_called_once_with(cohort)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_seeder_leaves_existing_vanguard_unchanged() -> None:
    existing_cohort = Cohort(name="Vanguard")
    result = MagicMock()
    result.first.return_value = existing_cohort
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    session.commit = AsyncMock()

    cohort = await ensure_default_cohort(session)

    assert cohort is existing_cohort
    session.add.assert_not_called()
    session.commit.assert_not_awaited()
