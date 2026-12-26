"""Check public Foundry inventory formatting and pagination."""

import discord

from src.integrations.foundry.models import Item
from src.views.discord.cogs.inventory import InventoryPages, inventory_pages


def test_inventory_pages_sort_items_and_keep_metadata() -> None:
    items = [
        Item(
            id="BBBBBBBBBBBBBBBB",
            uuid="Compendium.test.Item.B",
            name="Zeta *Armor*",
            type="armor",
            quantity=1,
            level=2,
            rarity="uncommon",
        ),
        Item(
            id="AAAAAAAAAAAAAAAA",
            uuid="Compendium.test.Item.A",
            name="Alpha Kit",
            type="equipment",
            quantity=3,
        ),
    ]

    pages = inventory_pages(items)

    assert len(pages) == 1
    assert pages[0].index("Alpha Kit") < pages[0].index("Zeta")
    assert "Qty 3" in pages[0]
    assert "Level 2" in pages[0]
    assert "uncommon" in pages[0]
    assert r"Zeta \*Armor\*" in pages[0]


def test_inventory_pages_keep_large_inventories_under_discord_limit() -> None:
    items = [
        Item(
            id=f"{index:016d}",
            uuid=f"Compendium.test.Item.{index}",
            name=f"Equipment {index} " + "x" * 100,
            type="equipment",
            quantity=index + 1,
        )
        for index in range(25)
    ]

    pages = inventory_pages(items)

    assert len(pages) > 1
    assert all(len(page) <= 1700 for page in pages)
    assert all(f"Equipment {index}" in "\n".join(pages) for index in range(25))


def test_inventory_pager_starts_on_first_page_and_disables_edges() -> None:
    items = [
        Item(
            id=f"{index:016d}",
            uuid=f"Compendium.test.Item.{index}",
            name=f"Equipment {index} " + "x" * 100,
            type="equipment",
            quantity=1,
        )
        for index in range(25)
    ]

    view = InventoryPages("Pilot", items)

    assert "Pilot · Foundry inventory" in view.content()
    assert "Page 1/" in view.content()
    assert view.previous.disabled
    assert not view.next_page.disabled
    assert all(isinstance(button, discord.ui.Button) for button in view.children)
