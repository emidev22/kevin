"""Check approval permissions and long character skill displays."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.views.discord.approvals import ApprovalButton
from src.views.discord.cogs.character_statistics import skill_pages


@pytest.mark.asyncio
async def test_approval_button_rejects_non_gm(monkeypatch):
    monkeypatch.setattr("src.views.discord.approvals.campaign_access.can_review", lambda *_: False)
    interaction = MagicMock(guild_id=1)
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    await ApprovalButton("retrain", 2, uuid4()).callback(interaction)
    interaction.response.send_message.assert_awaited_once_with("GM access required.")
    interaction.response.defer.assert_not_awaited()


def test_skill_pages_keep_all_skills_and_modifier_details():
    skills = {}
    for index in range(90):
        modifier = SimpleNamespace(
            label=f"Bonus {index}", value=2, type="item", source=None, enabled=True, ignored=False
        )
        skills[str(index)] = SimpleNamespace(label=f"Lore {index}", rank=2, modifier=7, modifiers=[modifier])
    snapshot = SimpleNamespace(statistics=SimpleNamespace(skills=skills))
    pages = skill_pages(snapshot)
    assert len(pages) > 1
    assert all(len(page) <= 1700 for page in pages)
    assert all(page.count("**") % 2 == 0 for page in pages)
    combined = "".join(pages)
    assert all(f"Lore {index}" in combined and f"Bonus {index}" in combined for index in range(90))
    assert "Expert" in combined and "+7" in combined
