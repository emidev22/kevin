"""Regression checks for snapshot replacement and degrees of success."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.application import character_statistics as stats


@pytest.mark.asyncio
async def test_import_keeps_last_snapshot_on_bad_upload_and_replaces_it_on_success(monkeypatch):
    check = {"slug": "perception", "label": "Perception", "rank": 1, "modifiers": [], "modifier": 5}
    export = {
        "schemaVersion": 1,
        "foundryVersion": "14",
        "system": {"id": "sf2e", "version": "1"},
        "exportedAt": "2026-12-09T12:00:00Z",
        "actor": {"id": "actor", "uuid": "Actor.actor", "name": "Pilot", "level": 1},
        "statistics": {
            "attributes": dict.fromkeys(("str", "dex", "con", "int", "wis", "cha"), 0),
            "skills": {},
            "saves": dict.fromkeys(("fortitude", "reflex", "will"), check),
            "perception": check,
            "armorClass": {**check, "value": 15},
        },
    }
    old_snapshot = {"previous": "snapshot"}
    character = MagicMock(foundry_actor_id="actor", foundry_statistics=old_snapshot)
    session = MagicMock(commit=AsyncMock())
    monkeypatch.setattr(stats, "lock_member", AsyncMock())
    monkeypatch.setattr(stats, "active_character", AsyncMock(return_value=character))

    with pytest.raises(stats.StatisticsError, match="valid SF2e"):
        await stats.import_statistics(session, 42, b"bad JSON")
    wrong_actor = {**export, "actor": {**export["actor"], "id": "someone-else"}}
    with pytest.raises(stats.StatisticsError, match="does not match"):
        await stats.import_statistics(session, 42, json.dumps(wrong_actor).encode())
    assert character.foundry_statistics == old_snapshot
    session.commit.assert_not_awaited()
    with pytest.raises(stats.StatisticsError, match="saved statistics are invalid"):
        await stats.get_statistics(session, 42)

    await stats.import_statistics(session, 42, json.dumps(export).encode())
    cached = await stats.get_statistics(session, 42)
    assert stats.available_checks(cached)["perception"].modifier == 5
    session.commit.assert_awaited_once()


@pytest.mark.parametrize(
    ("die", "base", "dc", "expected"),
    [
        (20, 0, 31, "Failure"),
        (1, 30, 20, "Success"),
        (10, 10, 10, "Critical success"),
        (10, 0, 20, "Critical failure"),
        (10, 0, None, None),
    ],
)
def test_roll_degrees_respect_thresholds_and_natural_results(monkeypatch, die, base, dc, expected):
    monkeypatch.setattr(stats, "randint", lambda *_: die)
    assert stats.roll_d20(base, dc=dc) == (die, die + base, expected)
