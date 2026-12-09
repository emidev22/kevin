"""Resolve Earn Income independently of how a task is offered."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlmodel import select

from src.application import ledger
from src.application.campaign_access import lock_member
from src.application.character_statistics import cached_statistics, roll_d20
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.integrations.foundry.export import CharacterExport, Skill

# Starfinder Player Core, Income Earned table. Columns: failure, trained,
# expert, master, legendary. The last row is for a level-20 critical success.
PAY_RATES = (
    (1, 1, 1, 1, 1),
    (1, 2, 2, 2, 2),
    (1, 3, 3, 3, 3),
    (1, 5, 5, 5, 5),
    (1, 7, 8, 8, 8),
    (2, 9, 10, 10, 10),
    (3, 15, 20, 20, 20),
    (4, 20, 25, 25, 25),
    (5, 25, 30, 30, 30),
    (6, 30, 40, 40, 40),
    (7, 40, 50, 60, 60),
    (8, 50, 60, 80, 80),
    (9, 60, 80, 100, 100),
    (10, 70, 100, 150, 150),
    (15, 80, 150, 200, 200),
    (20, 100, 200, 280, 280),
    (25, 130, 250, 360, 400),
    (30, 150, 300, 450, 550),
    (40, 200, 450, 700, 900),
    (60, 300, 600, 1_000, 1_300),
    (80, 400, 750, 1_500, 2_000),
    (0, 500, 900, 1_750, 3_000),
)


@dataclass(frozen=True)
class IncomeTask:
    """A task's check difficulty and its normal payout level."""

    level: int
    dc: int
    payout_level: int


@dataclass(frozen=True)
class IncomeResult:
    """Outcome of the check and the number of days actually worked."""

    die: int
    total: float
    degree: str
    daily_pay: int
    days_worked: int

    @property
    def credits(self) -> int:
        """Total pay for the days worked."""
        return self.daily_pay * self.days_worked


def resolve(task: IncomeTask, *, modifier: float, rank: int, days: int) -> IncomeResult:
    """Roll once for a work period. A critical failure ends it after day one."""
    if not 1 <= rank <= 4 or days < 1:
        raise ValueError("Earn Income requires a trained skill and at least one day.")
    if not (0 <= task.level <= 20 and 0 <= task.payout_level <= 20):
        raise ValueError("Earn Income task and payout levels must be between 0 and 20.")
    die, total, degree = roll_d20(modifier, dc=task.dc)
    assert degree is not None
    if degree == "Critical failure":
        return IncomeResult(die, total, degree, 0, 1)
    if degree == "Failure":
        daily_pay = PAY_RATES[task.level][0]
    else:
        payout_level = task.payout_level + (degree == "Critical success")
        daily_pay = PAY_RATES[payout_level][rank]
    return IncomeResult(die, total, degree, daily_pay, days)


LEVEL_DCS = (14, 15, 16, 18, 19, 20, 22, 23, 24, 26, 27, 28, 30, 31, 32, 34, 35, 36, 38, 39, 40)


def eligible_skills(export: CharacterExport) -> dict[str, Skill]:
    """Return the trained skills available for automatic jobs."""
    return {
        key: skill
        for key, skill in export.statistics.skills.items()
        if skill.rank and (skill.lore or key in {"crafting", "performance"})
    }


def automatic_task(character_level: int) -> IncomeTask:
    """Choose a standard task for the character's campaign level."""
    level = min(20, max(0, character_level))
    return IncomeTask(level, LEVEL_DCS[level], level)


async def work(
    session: AsyncSession,
    *,
    discord_id: int,
    guild_id: int | None,
    interaction_id: int,
    skill_key: str,
    days: int,
) -> tuple[IncomeTask, IncomeResult] | None:
    """Record the downtime spend and any credit gain in one transaction."""
    ledger.authorize(guild_id, set(), discord_id, discord_id)
    await lock_member(session, discord_id)
    prior = await session.exec(select(LedgerTransaction.id).where(LedgerTransaction.interaction_id == interaction_id))
    if prior.first() is not None:
        return None
    character = await ledger.active_character(session, discord_id)
    if not 1 <= days <= character.downtime:
        raise ledger.LedgerError("Choose at least one day and no more than your available downtime.")
    skill = eligible_skills(cached_statistics(character)).get(skill_key)
    if skill is None or not skill.rank:
        raise ledger.LedgerError("Choose a trained Crafting, Performance, or Lore skill.")
    task = automatic_task(character.level)
    result = resolve(task, modifier=skill.modifier, rank=skill.rank, days=days)
    if character.credits + result.credits > ledger.MAX_BALANCE:
        raise ledger.LedgerError("The resulting credit balance exceeds the supported range.")

    description = f"Earn Income · {skill.label[:100]} · Level {task.level} · {result.degree}"
    note = f"d20 {result.die}, total {result.total:g} vs DC {task.dc}. {result.credits:,} credits earned."
    character.downtime -= result.days_worked
    character.credits += result.credits
    session.add(
        LedgerTransaction(
            character_id=character.id,
            amount=-result.days_worked,
            resource=ResourceType.DOWNTIME,
            transaction_type=TransactionType.DOWNTIME,
            description=description,
            user_notes=note,
            authorizer_discord_id=discord_id,
            interaction_id=interaction_id,
        )
    )
    if result.credits:
        # The debit owns the interaction key. Both rows commit or roll back together.
        session.add(
            LedgerTransaction(
                character_id=character.id,
                amount=result.credits,
                resource=ResourceType.CREDITS,
                transaction_type=TransactionType.GAIN,
                description=description,
                user_notes=note,
                authorizer_discord_id=discord_id,
            )
        )
    await session.commit()
    return task, result
