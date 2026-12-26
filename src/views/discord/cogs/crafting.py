"""Commands for crafting catalog items during downtime."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from src.application import character_statistics, crafting, ledger, shop_catalog
from src.application.campaign_access import is_campaign_guild
from src.database import async_session_maker
from src.views.discord.inventory_handoff import handoff_delivery
from src.views.discord.permissions import campaign_guild, permission

if TYPE_CHECKING:
    from src.models.crafting import CraftingProject

WorkDays = app_commands.Range[int, 0, ledger.MAX_BALANCE]


def summary(project: CraftingProject) -> str:
    """Summarize the crafting check and costs."""
    name = discord.utils.escape_markdown(project.item_name[:200])
    message = (
        f"**{name}** · {project.status.capitalize()}\n"
        f"Crafting check: {project.check_result}\n"
        f"Spent {project.setup_days + project.extra_days} DT and {project.upbs_spent:,} UPBs."
    )
    if project.status == "queued":
        message += "\nItem delivery to Foundry is queued."
    elif project.status == "refunded":
        message += "\nFoundry delivery failed and the ledger records the refund."
    return message


def quote_text(offered: crafting.CraftQuote) -> str:
    """Show the exact time and materials for each possible result."""
    name = discord.utils.escape_markdown(offered.item_name[:200])
    ordinary_days, ordinary_balance = offered.success_cost(critical=False)
    critical_days, critical_balance = offered.success_cost(critical=True)
    return (
        f"**Craft {name}** · Catalog price **{offered.price:,} UPBs**\n"
        f"Setup: **{offered.setup_days} DT** · Initial materials on success: **{offered.upfront:,} UPBs**\n"
        f"Success: **{offered.setup_days + ordinary_days} DT**, "
        f"**{ordinary_balance:,} UPBs** remaining to pay\n"
        f"Critical success: **{offered.setup_days + critical_days} DT**, "
        f"**{critical_balance:,} UPBs** remaining to pay\n"
        f"Failure: **{offered.setup_days} DT**, no material cost. "
        f"Critical failure: **{offered.setup_days} DT** and **{offered.critical_loss:,} UPBs** lost.\n"
        "By confirming, you attest that you have the required feats, tools, workshop and item access."
    )


class CraftConfirmation(discord.ui.View):
    """Bind the confirmation to its player and the command that produced it."""

    def __init__(
        self, *, discord_id: int, guild_id: int | None, interaction_id: int, offered: crafting.CraftQuote
    ) -> None:
        super().__init__(timeout=180)
        self.discord_id = discord_id
        self.guild_id = guild_id
        self.interaction_id = interaction_id
        self.offered = offered

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Only the requesting player can spend their resources."""
        if (
            is_campaign_guild(interaction.guild_id)
            and interaction.user.id == self.discord_id
            and interaction.guild_id == self.guild_id
        ):
            return True
        await interaction.response.send_message("Only the player who requested this quote can confirm it.")
        return False

    @discord.ui.button(label="Confirm craft", style=discord.ButtonStyle.primary)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Resolve the confirmed quote and replace the preview with its result."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                project = await crafting.confirm(
                    session,
                    discord_id=self.discord_id,
                    interaction_id=self.interaction_id,
                    offered=self.offered,
                )
        except (ledger.LedgerError, character_statistics.StatisticsError) as exc:
            self.stop()
            await interaction.edit_original_response(content=str(exc), view=None)
            return
        if project is None:
            return
        self.stop()
        interaction.client.dispatch("campaign_work_added")
        try:
            await interaction.edit_original_response(
                content=summary(project),
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        finally:
            if project.delivery_id is not None:
                await handoff_delivery(project.delivery_id)


class CraftingCog(commands.Cog):
    """Show a crafting quote and request the player's confirmation."""

    async def item_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest catalog items with an eligible price format."""
        if not is_campaign_guild(interaction.guild_id):
            return []
        async with async_session_maker() as session:
            items = await shop_catalog.search_items(session, current.strip(), limit=25)
        choices = []
        for item in items:
            try:
                cost = crafting.unit_price(item.price)
            except ledger.LedgerError:
                continue
            suffix = f" · {cost:,} UPBs · {item.pack_id[:24]}"
            choices.append(
                app_commands.Choice(
                    name=item.name[: 100 - len(suffix)] + suffix, value=shop_catalog.item_choice_value(item)
                )
            )
        return choices

    @app_commands.command(name="craft", description="Preview and confirm crafting a catalog item.")
    @permission("player")
    @campaign_guild()
    @app_commands.autocomplete(item=item_choices)
    @app_commands.describe(
        work_dt="Extra downtime to reduce the material cost",
        formula="You have the formula for this item",
    )
    async def craft(
        self,
        interaction: discord.Interaction,
        item: str,
        work_dt: WorkDays = 0,
        formula: bool = False,
    ) -> None:
        """Show the quote without spending resources or rolling."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                character = await ledger.active_character(session, interaction.user.id)
                offered = await crafting.quote(
                    session, character, item_choice=item, work_days=work_dt, has_formula=formula
                )
        except (ledger.LedgerError, character_statistics.StatisticsError) as exc:
            await interaction.followup.send(str(exc))
            return
        await interaction.followup.send(
            quote_text(offered),
            view=CraftConfirmation(
                discord_id=interaction.user.id,
                guild_id=interaction.guild_id,
                interaction_id=interaction.id,
                offered=offered,
            ),
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    """Install crafting commands."""
    await bot.add_cog(CraftingCog())
