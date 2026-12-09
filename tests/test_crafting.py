"""Exercise catalog price conversion and crafting accounting."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import crafting
from src.models.crafting import CraftingProject


@pytest.mark.parametrize(
    ("raw", "expected"),
    [({"value": {"sp": 501}}, 501), ({"value": {"cp": 1, "gp": 1}}, 11), ({"value": {"credits": 20}}, 20)],
)
def test_unit_price_matches_foundry(raw, expected):
    assert crafting.unit_price(raw) == expected


def test_unit_price_rejects_a_bundle():
    with pytest.raises(crafting.ledger.LedgerError, match="single-item"):
        crafting.unit_price({"value": {"sp": 5}, "per": 10})


@pytest.mark.asyncio
async def test_confirmation_and_refund_use_actual_spending(monkeypatch):
    character = SimpleNamespace(id=uuid4(), level=5, downtime=20, upbs=600, foundry_actor_id="actor")
    item = SimpleNamespace(uuid="Compendium.pack.Item.test", name="Test Item", level=5, price={"value": {"sp": 500}})
    skill = SimpleNamespace(rank=2, modifier=13)
    snapshot = SimpleNamespace(statistics=SimpleNamespace(skills={"crafting": skill}))
    session = MagicMock(commit=AsyncMock(), flush=AsyncMock(), get=AsyncMock(return_value=character))
    monkeypatch.setattr(crafting, "lock_member", AsyncMock())
    monkeypatch.setattr(crafting.ledger, "interaction_recorded", AsyncMock(return_value=False))
    monkeypatch.setattr(crafting.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(crafting, "cached_statistics", lambda _: snapshot)
    monkeypatch.setattr(crafting.shop_catalog, "get_selected_item", AsyncMock(return_value=item))
    monkeypatch.setattr(crafting, "roll_d20", lambda *args, **kwargs: (12, 25, "Success"))

    offered = await crafting.quote(session, character, item_choice=item.uuid, work_days=13, has_formula=True)
    assert offered.success_cost(critical=False) == (13, 120)
    assert offered.success_cost(critical=True) == (13, 0)
    assert (character.downtime, character.upbs) == (20, 600)
    item.price = {"value": {"sp": 510}}
    with pytest.raises(crafting.ledger.LedgerError, match="changed"):
        await crafting.confirm(session, discord_id=11, interaction_id=1, offered=offered)
    session.commit.assert_not_awaited()
    item.price = {"value": {"sp": 500}}
    project = await crafting.confirm(session, discord_id=11, interaction_id=1, offered=offered)

    delivery = next(
        call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], crafting.InventoryDelivery)
    )
    assert project.status == "queued"
    assert (delivery.id, delivery.item_ref, delivery.quantity) == (project.delivery_id, item.uuid, 1)
    assert (character.downtime, character.upbs) == (6, 230)

    crafting.ledger.interaction_recorded.return_value = True
    assert await crafting.confirm(session, discord_id=11, interaction_id=1, offered=offered) is None
    session.commit.assert_awaited_once()

    lookup = MagicMock()
    lookup.first.return_value = project
    lookup.one.return_value = 11
    session.exec = AsyncMock(return_value=lookup)
    delivery.status = "executing"
    await crafting.settle_delivery(session, delivery)
    assert project.status == "queued"
    delivery.status = "failed"
    await crafting.settle_delivery(session, delivery)
    await crafting.settle_delivery(session, delivery)
    assert project.status == "refunded"
    assert (character.downtime, character.upbs) == (20, 600)


@pytest.mark.asyncio
async def test_critical_failure_uses_only_setup_and_lost_materials(monkeypatch):
    character = SimpleNamespace(id=uuid4(), level=1, downtime=2, upbs=100, foundry_actor_id="actor")
    item = SimpleNamespace(uuid="item", name="Test", level=1, price={"value": {"sp": 101}})
    skill = SimpleNamespace(rank=1, modifier=0)
    session = MagicMock(commit=AsyncMock())
    monkeypatch.setattr(crafting, "lock_member", AsyncMock())
    monkeypatch.setattr(crafting.ledger, "interaction_recorded", AsyncMock(return_value=False))
    monkeypatch.setattr(crafting.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(
        crafting, "cached_statistics", lambda _: SimpleNamespace(statistics=SimpleNamespace(skills={"crafting": skill}))
    )
    monkeypatch.setattr(crafting.shop_catalog, "get_selected_item", AsyncMock(return_value=item))
    monkeypatch.setattr(crafting, "roll_d20", lambda *args, **kwargs: (1, 1, "Critical failure"))

    offered = await crafting.quote(session, character, item_choice="item", work_days=0, has_formula=False)
    character.upbs = 150
    project = await crafting.confirm(session, discord_id=11, interaction_id=1, offered=offered)

    assert isinstance(project, CraftingProject)
    assert project.status == "failed"
    assert (character.downtime, character.upbs) == (0, 144)
