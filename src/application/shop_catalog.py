"""Refresh and query the Shop Catalog, sourced from Foundry equipment."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import md5
from itertools import batched
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select, text

from src.integrations.foundry import APIError
from src.models.foundry_compendium import FoundryCompendiumImage, FoundryCompendiumItem

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.integrations.foundry import FoundryClient
    from src.integrations.foundry.models import Item

DEFAULT_PACK = "sf2e.equipment"
# Physical item types accepted by Starforge's inventory API.
PHYSICAL_ITEM_TYPES = frozenset(
    {"armor", "backpack", "book", "consumable", "equipment", "shield", "treasure", "weapon"}
)


class ShopSyncError(RuntimeError):
    """The selected Foundry catalog could not safely replace the saved snapshot."""


class CatalogPriceError(ValueError):
    """A catalog entry has no usable single-item price."""


# SF2e stores prices in these denominations and rounds copper value up to credits.
COPPER_PER_UNIT = {"cp": 1, "sp": 10, "gp": 100, "pp": 1000, "credits": 10, "upb": 10}


def unit_price_credits(raw_price: dict[str, Any] | None) -> int:
    """Normalize a Foundry single-item price to whole credits."""
    price = raw_price or {}
    value = price.get("value")
    if (
        not isinstance(value, dict)
        or not value
        or price.get("per", 1) != 1
        or any(unit not in COPPER_PER_UNIT or type(count) is not int or count < 0 for unit, count in value.items())
    ):
        raise CatalogPriceError("This item needs a supported single-item catalog price.")
    copper = sum(COPPER_PER_UNIT[unit] * count for unit, count in value.items())
    credits = (copper + 9) // 10
    return credits


@dataclass
class ShopSyncResult:
    """Counts for the equipment and images handled by an import."""

    pack_counts: dict[str, int] = field(default_factory=dict)
    images: int = 0
    missing_images: int = 0


async def _download_image(client: FoundryClient, path: str) -> FoundryCompendiumImage | None:
    try:
        media_type, content = await client.compendiums.image(path)
    except APIError as error:
        if error.code == "image_not_found":
            return None
        raise
    return FoundryCompendiumImage(path=path, media_type=media_type, content=content)


async def _refresh_images(
    session: AsyncSession, client: FoundryClient, paths: set[str], result: ShopSyncResult
) -> None:
    table = FoundryCompendiumImage.__table__  # pyright: ignore[reportAttributeAccessIssue]
    for batch in batched(sorted(paths), 12, strict=False):
        images = await asyncio.gather(*(_download_image(client, path) for path in batch), return_exceptions=True)
        for image in images:
            if isinstance(image, BaseException):
                raise image
        rows = [image.model_dump() for image in images if isinstance(image, FoundryCompendiumImage)]
        if rows:
            statement = insert(table).values(rows)
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[table.c.path],
                    set_={"media_type": statement.excluded.media_type, "content": statement.excluded.content},
                    where=(table.c.content != statement.excluded.content)
                    | (table.c.media_type != statement.excluded.media_type),
                )
            )
        result.images += len(rows)
        result.missing_images += len(batch) - len(rows)


def _equipment_from_pack(pack_id: str, items: list[Item]) -> dict[str, Item]:
    equipment = {}
    for item in items:
        if item.type not in PHYSICAL_ITEM_TYPES:
            continue
        if item.uuid != f"Compendium.{pack_id}.Item.{item.id}" or item.uuid in equipment:
            raise ShopSyncError(f"Invalid or duplicate item UUID in pack {pack_id}")
        equipment[item.uuid] = item
    return equipment


async def sync_packs(
    session: AsyncSession, client: FoundryClient, pack_ids: Sequence[str] = (DEFAULT_PACK,)
) -> ShopSyncResult:
    """Refresh selected packs and their shared image files in one transaction."""
    result = ShopSyncResult()
    image_paths: set[str] = set()
    table = FoundryCompendiumItem.__table__  # pyright: ignore[reportAttributeAccessIssue]
    async with session.begin():
        # Use the two-key advisory lock space, separate from onboarding's Discord ID locks.
        await session.execute(text("SELECT pg_advisory_xact_lock(7142, 1)"))
        status = await client.status()
        if not status.connected or status.system_id != "sf2e":
            raise ShopSyncError("Starforge must be connected to an SF2e world")

        for pack_id in dict.fromkeys(pack_ids):
            equipment = _equipment_from_pack(pack_id, await client.compendiums.index(pack_id))
            image_paths.update(item.img for item in equipment.values() if item.img)
            synced_at = datetime.now(UTC)
            for batch in batched(equipment.values(), 500, strict=False):
                statement = insert(table).values(
                    [
                        {
                            "uuid": item.uuid,
                            "pack_id": pack_id,
                            "name": item.name,
                            "item_type": item.type,
                            "level": item.level,
                            "rarity": item.rarity,
                            "price": item.price,
                            "img": item.img,
                            "description": item.description,
                            "listed": True,
                            "synced_at": synced_at,
                        }
                        for item in batch
                    ]
                )
                await session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[table.c.uuid],
                        set_={
                            column.name: statement.excluded[column.name] for column in table.c if not column.primary_key
                        },
                    )
                )
            await session.execute(
                update(table)
                .where(table.c.pack_id == pack_id, table.c.listed, table.c.uuid.not_in(equipment))
                .values(listed=False)
            )
            result.pack_counts[pack_id] = len(equipment)
        await _refresh_images(session, client, image_paths, result)
    return result


async def search_items(session: AsyncSession, name: str = "", *, limit: int = 20) -> list[FoundryCompendiumItem]:
    """Find listed equipment by case-insensitive name without contacting Foundry."""
    item_name = col(FoundryCompendiumItem.name)
    statement = (
        select(FoundryCompendiumItem)
        .where(col(FoundryCompendiumItem.listed), item_name.icontains(name, autoescape=True))
        .order_by(
            (func.lower(item_name) == func.lower(name)).desc(),
            item_name.istartswith(name, autoescape=True).desc(),
            func.lower(item_name),
            FoundryCompendiumItem.uuid,
        )
        .limit(limit)
    )
    return list((await session.exec(statement)).all())


async def get_item(session: AsyncSession, item_uuid: str) -> FoundryCompendiumItem | None:
    """Look up a listed item by its exact Foundry UUID."""
    statement = select(FoundryCompendiumItem).where(
        col(FoundryCompendiumItem.listed), FoundryCompendiumItem.uuid == item_uuid
    )
    return (await session.exec(statement)).one_or_none()


def item_choice_value(item: FoundryCompendiumItem) -> str:
    """Keep even long Foundry UUIDs selectable within Discord's choice limit."""
    if len(item.uuid) <= 100:
        return item.uuid
    return "catalog:" + md5(item.uuid.encode(), usedforsecurity=False).hexdigest()


async def get_selected_item(session: AsyncSession, value: str) -> FoundryCompendiumItem | None:
    """Resolve a catalog choice or a raw Foundry UUID to the listed item."""
    if not value.startswith("catalog:"):
        return await get_item(session, value)
    matches = (
        await session.exec(
            select(FoundryCompendiumItem)
            .where(col(FoundryCompendiumItem.listed), func.md5(FoundryCompendiumItem.uuid) == value[8:])
            .limit(2)
        )
    ).all()
    return matches[0] if len(matches) == 1 else None


async def get_image(session: AsyncSession, item_uuid: str) -> FoundryCompendiumImage | None:
    """Retrieve the cached image for a Foundry item UUID."""
    statement = (
        select(FoundryCompendiumImage)
        .join(FoundryCompendiumItem, col(FoundryCompendiumItem.img) == col(FoundryCompendiumImage.path))
        .where(FoundryCompendiumItem.uuid == item_uuid)
    )
    return (await session.exec(statement)).one_or_none()
