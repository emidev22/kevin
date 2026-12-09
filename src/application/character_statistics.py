"""Import prepared Foundry stats and resolve Starfinder checks."""

from __future__ import annotations

import json
from random import randint
from typing import TYPE_CHECKING

from pydantic import ValidationError

from src.application.campaign_access import lock_member
from src.application.ledger import active_character
from src.integrations.foundry.export import CharacterExport, Check

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.models.character import Character

MAX_EXPORT_BYTES = 256 * 1024


class StatisticsError(ValueError):
    """An export or check cannot be used."""


async def import_statistics(session: AsyncSession, discord_id: int, data: bytes) -> CharacterExport:
    """Replace the player's snapshot after validation and actor matching."""
    if len(data) > MAX_EXPORT_BYTES:
        raise StatisticsError("The Foundry export must be 256 KiB or smaller.")
    try:
        export = CharacterExport.model_validate_json(data)
        payload = export.model_dump(mode="json")
        # PostgreSQL JSONB does not accept nonfinite numbers.
        json.dumps(payload, allow_nan=False)
    except (ValidationError, ValueError) as exc:
        raise StatisticsError("Upload a valid SF2e statistics JSON export from Fluxgate.") from exc

    await lock_member(session, discord_id)
    character = await active_character(session, discord_id)
    if not character.foundry_actor_id or export.actor.id != character.foundry_actor_id:
        raise StatisticsError("That export does not match your active character's linked Foundry actor.")
    character.foundry_statistics = payload
    await session.commit()
    return export


async def get_statistics(session: AsyncSession, discord_id: int) -> CharacterExport:
    """Read the active character's cached statistics without contacting Foundry."""
    return cached_statistics(await active_character(session, discord_id))


def cached_statistics(character: Character) -> CharacterExport:
    """Read the snapshot only if it still matches the character's linked actor."""
    if character.foundry_statistics is None:
        raise StatisticsError("Import your Foundry stats with /character import first.")
    try:
        export = CharacterExport.model_validate(character.foundry_statistics)
    except ValidationError as exc:
        raise StatisticsError("Your saved statistics are invalid. Import them again with /character import.") from exc
    if export.actor.id != character.foundry_actor_id:
        raise StatisticsError("Your Foundry actor changed. Import its stats with /character import.")
    return export


def available_checks(export: CharacterExport) -> dict[str, Check]:
    """Use stable choice keys and keep skill keys distinct from save keys."""
    stats = export.statistics
    return {
        "perception": stats.perception,
        "fortitude": stats.saves.fortitude,
        "reflex": stats.saves.reflex,
        "will": stats.saves.will,
        **{f"skill:{slug}": skill for slug, skill in stats.skills.items()},
    }


def roll_d20(base: float = 0, adjustment: int = 0, dc: int | None = None) -> tuple[int, float, str | None]:
    """Roll a d20 and determine its degree of success when a DC is supplied."""
    die = randint(1, 20)
    total = die + base + adjustment
    if dc is None:
        return die, total, None
    margin = total - dc
    if margin >= 10:
        degree = 3
    elif margin >= 0:
        degree = 2
    elif margin > -10:
        degree = 1
    else:
        degree = 0
    if die == 20:
        degree = min(3, degree + 1)
    elif die == 1:
        degree = max(0, degree - 1)
    return die, total, ("Critical failure", "Failure", "Success", "Critical success")[degree]
