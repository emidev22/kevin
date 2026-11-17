from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from src.models.cohort import Cohort
from src.services.cohort_service import CohortService


@pytest.mark.asyncio
async def test_list_cohorts_with_player_counts_uses_outer_join_and_count() -> None:
    cohort = Cohort(name="Vanguard")
    result_rows = [(cohort, 3)]
    result = MagicMock()
    result.all.return_value = result_rows
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)

    cohorts = await CohortService.list_cohorts_with_player_counts(session)
    query = session.exec.await_args.args[0]
    query_sql = str(query.compile(dialect=postgresql.dialect()))

    assert cohorts == result_rows
    assert "LEFT OUTER JOIN players" in query_sql
    assert "count(players.id)" in query_sql


@pytest.mark.asyncio
async def test_list_matching_cohort_names_filters_and_limits_in_database() -> None:
    result = MagicMock()
    result.all.return_value = ["Vanguard"]
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)

    names = await CohortService.list_matching_cohort_names(session, "van")
    query = session.exec.await_args.args[0]
    query_sql = str(query.compile(dialect=postgresql.dialect()))

    assert names == ["Vanguard"]
    assert "ILIKE" in query_sql
    assert "LIMIT" in query_sql
