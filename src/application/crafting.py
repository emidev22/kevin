"""Resolve catalog crafting and stage finished items for Foundry delivery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlmodel import select

from src.application import ledger, shop_catalog
from src.application.campaign_access import lock_member
from src.application.character_statistics import cached_statistics, roll_d20
from src.application.earn_income import LEVEL_DCS, PAY_RATES
from src.models.character import Character
from src.models.crafting import CraftingProject
from src.models.inventory_delivery import InventoryDelivery
from src.models.player import Player
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


def unit_price(raw_price: dict | None) -> int:
    """Convert the catalog credit price to UPBs at one per credit."""
    try:
        price = shop_catalog.unit_price_credits(raw_price)
    except shop_catalog.CatalogPriceError as exc:
        raise ledger.LedgerError(str(exc)) from exc
    if price > ledger.MAX_BALANCE:
        raise ledger.LedgerError("The catalog price exceeds the supported range.")
    return price


@dataclass(frozen=True)
class CraftQuote:
    """Inputs and terms the player confirmed."""

    character_id: UUID
    actor_id: str
    item_ref: str
    item_name: str
    price: int
    setup_days: int
    work_days: int
    dc: int
    modifier: float
    normal_savings: int
    critical_savings: int

    @property
    def upfront(self) -> int:
        """Materials reserved for the attempt, rounded up."""
        return (self.price + 1) // 2

    @property
    def critical_loss(self) -> int:
        """Materials lost on a critical failure."""
        return (self.upfront + 9) // 10

    def success_cost(self, *, critical: bool) -> tuple[int, int]:
        """Return extra days actually needed and the remaining UPB payment."""
        rate = self.critical_savings if critical else self.normal_savings
        unpaid = self.price - self.upfront
        days = min(self.work_days, (unpaid + rate - 1) // rate)
        return days, max(0, unpaid - days * rate)


async def already_recorded(session: AsyncSession, interaction_id: int) -> bool:
    """Detect a repeated confirmation."""
    debit = await session.exec(select(LedgerTransaction.id).where(LedgerTransaction.interaction_id == interaction_id))
    return debit.first() is not None


def record(
    session: AsyncSession,
    *,
    character: Character,
    project: CraftingProject,
    discord_id: int,
    resource: ResourceType,
    amount: int,
    interaction_id: int | None = None,
    description: str = "Crafting",
) -> None:
    """Stage a crafting ledger entry and balance change in the current transaction."""
    new_balance = ledger.balance(character, resource) + amount
    if not 0 <= new_balance <= ledger.MAX_BALANCE:
        raise ledger.LedgerError(f"The resulting {resource.value} balance is outside the supported range.")
    setattr(character, resource.value, new_balance)
    session.add(
        LedgerTransaction(
            character_id=character.id,
            resource=resource,
            amount=amount,
            transaction_type=TransactionType.DOWNTIME if amount < 0 else TransactionType.GAIN,
            description=description,
            user_notes=f"{project.item_name[:150]} · Project {project.id.hex[:8]}",
            authorizer_discord_id=discord_id,
            interaction_id=interaction_id,
        )
    )


async def quote(
    session: AsyncSession,
    character: Character,
    *,
    item_choice: str,
    work_days: int,
    has_formula: bool,
) -> CraftQuote:
    """Validate the item and prepare exact costs without spending or rolling."""
    if not 0 <= work_days <= ledger.MAX_BALANCE:
        raise ledger.LedgerError("Enter a valid number of extra downtime days.")
    if not character.foundry_actor_id:
        raise ledger.LedgerError("Your character needs a linked Foundry actor.")
    item = await shop_catalog.get_selected_item(session, item_choice)
    if item is None:
        raise ledger.LedgerError("Choose an item from the Foundry catalog.")
    item_level = item.level if item.level is not None else 0
    if not 0 <= item_level <= min(character.level, 20):
        raise ledger.LedgerError("Choose an item at or below your character's level.")
    skill = cached_statistics(character).statistics.skills.get("crafting")
    minimum_rank = 4 if item_level >= 17 else 3 if item_level >= 9 else 1
    if skill is None or (skill.rank or 0) < minimum_rank:
        raise ledger.LedgerError("Your imported Crafting rank is too low for this item.")
    assert skill.rank is not None
    price = unit_price(item.price)
    setup_days = 1 if has_formula else 2
    level = min(20, character.level)
    return CraftQuote(
        character.id,
        character.foundry_actor_id,
        item.uuid,
        item.name,
        price,
        setup_days,
        work_days,
        LEVEL_DCS[item_level],
        skill.modifier,
        PAY_RATES[level][skill.rank],
        PAY_RATES[level + 1][skill.rank],
    )


async def confirm(
    session: AsyncSession,
    *,
    discord_id: int,
    interaction_id: int,
    offered: CraftQuote,
) -> CraftingProject | None:
    """Recheck the quote, roll once, and save the spending and delivery together."""
    await lock_member(session, discord_id)
    if await already_recorded(session, interaction_id):
        return None
    character = await ledger.active_character(session, discord_id)
    current = await quote(
        session,
        character,
        item_choice=offered.item_ref,
        work_days=offered.work_days,
        has_formula=offered.setup_days == 1,
    )
    if current != offered:
        raise ledger.LedgerError("The item or character stats changed. Run /craft again for a new quote.")
    normal_days, normal_balance = offered.success_cost(critical=False)
    if character.downtime < offered.setup_days + normal_days or character.upbs < offered.upfront + normal_balance:
        raise ledger.LedgerError(
            f"You need {offered.setup_days + normal_days} DT and "
            f"{offered.upfront + normal_balance:,} UPBs to cover this quote."
        )

    die, total, degree = roll_d20(offered.modifier, dc=offered.dc)
    succeeded = degree in {"Success", "Critical success"}
    extra_days, remainder = offered.success_cost(critical=degree == "Critical success") if succeeded else (0, 0)
    materials = offered.upfront + remainder if succeeded else 0
    if degree == "Critical failure":
        materials = offered.critical_loss
    project = CraftingProject(
        character_id=character.id,
        item_ref=offered.item_ref,
        item_name=offered.item_name,
        price=offered.price,
        setup_days=offered.setup_days,
        extra_days=extra_days,
        upbs_spent=materials,
        check_result=f"{degree} (d20 {die}, total {total:g} vs DC {offered.dc})",
        status="queued" if succeeded else "failed",
    )
    if succeeded:
        delivery = InventoryDelivery(
            character_id=character.id,
            actor_id=offered.actor_id,
            interaction_id=interaction_id,
            requested_by=discord_id,
            kind="add_item",
            item_ref=offered.item_ref,
            item_name=offered.item_name,
            quantity=1,
            note="Crafted during downtime",
        )
        session.add(delivery)
        await session.flush()
        project.delivery_id = delivery.id
    session.add(project)
    record(
        session,
        character=character,
        project=project,
        discord_id=discord_id,
        resource=ResourceType.DOWNTIME,
        amount=-(offered.setup_days + extra_days),
        interaction_id=interaction_id,
    )
    if materials:
        record(
            session,
            character=character,
            project=project,
            discord_id=discord_id,
            resource=ResourceType.UPBS,
            amount=-materials,
        )
    await session.commit()
    return project


async def settle_delivery(session: AsyncSession, delivery: InventoryDelivery) -> None:
    """Close a delivered project or compensate its recorded costs on confirmed failure."""
    project = (await session.exec(select(CraftingProject).where(CraftingProject.delivery_id == delivery.id))).first()
    if project is None or project.status != "queued":
        return
    if delivery.status == "completed":
        project.status = "delivered"
        return
    if delivery.status != "failed":
        return
    owner_id = (
        await session.exec(select(Player.discord_id).join(Character).where(Character.id == project.character_id))
    ).one()
    await lock_member(session, owner_id)
    character = await session.get(Character, project.character_id)
    assert character is not None
    for resource, amount in (
        (ResourceType.DOWNTIME, project.setup_days + project.extra_days),
        (ResourceType.UPBS, project.upbs_spent),
    ):
        if amount:
            record(
                session,
                character=character,
                project=project,
                discord_id=owner_id,
                resource=resource,
                amount=amount,
                description="Crafting delivery refund",
            )
    project.status = "refunded"
