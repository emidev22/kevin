"""Discord purchase quotes and confirmations."""

import discord
from discord import app_commands
from discord.ext import commands

from src.application import ledger, purchases, sales, shop_catalog
from src.config import settings
from src.database import async_session_maker
from src.integrations.foundry import FoundryClient
from src.views.discord.cogs.inventory import removal_choices
from src.views.discord.inventory_handoff import handoff_delivery

Amount = app_commands.Range[int, 1, ledger.MAX_BALANCE]
Comment = app_commands.Range[str, 1, 500]


class BuyConfirmation(discord.ui.View):
    """Allow the buyer to confirm the exact price and target they saw."""

    def __init__(self, interaction: discord.Interaction, offered: purchases.PurchaseQuote, comment: str | None) -> None:
        super().__init__(timeout=180)
        self.discord_id = interaction.user.id
        self.guild_id = interaction.guild_id
        self.interaction_id = interaction.id
        self.offered = offered
        self.comment = comment

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Restrict confirmation to the buyer in the campaign server."""
        if interaction.user.id == self.discord_id and interaction.guild_id == self.guild_id:
            return True
        await interaction.response.send_message("Only the player who requested this quote can confirm it.")
        return False

    @discord.ui.button(label="Confirm purchase", style=discord.ButtonStyle.primary)
    async def buy(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Charge the buyer and queue the delivery."""
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                delivery = await purchases.confirm(
                    session,
                    discord_id=self.discord_id,
                    interaction_id=self.interaction_id,
                    offered=self.offered,
                    comment=self.comment,
                )
        except ledger.LedgerError as exc:
            self.stop()
            await interaction.edit_original_response(content=str(exc), view=None)
            return
        if delivery is None:
            return
        self.stop()
        interaction.client.dispatch("campaign_work_added")
        item = discord.utils.escape_markdown(self.offered.item_name[:200])
        cost = f"{self.offered.total:,} credits"
        if self.offered.downtime:
            cost += f" and {self.offered.downtime} DT"
        try:
            await interaction.edit_original_response(
                content=f"Purchased **{self.offered.quantity:,} x {item}** for **{cost}**. Foundry delivery is queued.",
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        finally:
            await handoff_delivery(delivery.id)


def sale_client() -> FoundryClient:
    """Connect to the live inventory for a sale."""
    if not settings.FOUNDRY_MIDDLEWARE_URL:
        raise ledger.LedgerError("Foundry inventory is unavailable.")
    return FoundryClient(settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value())


class SellConfirmation(discord.ui.View):
    """Confirm the seller's quoted stack and payout."""

    def __init__(self, interaction: discord.Interaction, offered: sales.SaleQuote, comment: str | None) -> None:
        super().__init__(timeout=180)
        self.seller = interaction.user.id
        self.request_id = interaction.id
        self.offered = offered
        self.comment = comment

    @discord.ui.button(label="Confirm sale", style=discord.ButtonStyle.primary)
    async def sell(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Queue removal and let delivery reconciliation handle payment."""
        if interaction.user.id != self.seller or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Only the seller can confirm this quote.")
            return
        await interaction.response.defer()
        try:
            async with sale_client() as client, async_session_maker() as session:
                delivery = await sales.confirm(
                    session, client.inventory, self.seller, self.request_id, self.offered, self.comment
                )
        except ledger.LedgerError as exc:
            self.stop()
            await interaction.edit_original_response(content=str(exc), view=None)
            return
        if delivery is None:
            return
        self.stop()
        interaction.client.dispatch("campaign_work_added")
        try:
            await interaction.edit_original_response(
                content=f"Sale queued. Kevin will pay {self.offered.payout:,} credits after Foundry confirms removal.",
                view=None,
            )
        finally:
            await handoff_delivery(delivery.id)


class ShoppingCog(commands.Cog):
    """Let players buy eligible catalog items for their active character."""

    async def item_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest priced, eligible catalog items."""
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID:
            return []
        try:
            async with async_session_maker() as session:
                character = await ledger.active_character(session, interaction.user.id)
                items = await shop_catalog.search_items(session, current.strip(), limit=25)
        except ledger.LedgerError:
            return []
        choices = []
        for item in items:
            try:
                purchases.check_availability(item, character)
                price = shop_catalog.unit_price_credits(item.price)
            except ledger.LedgerError, shop_catalog.CatalogPriceError:
                continue
            suffix = f" · {price:,} credits · {item.rarity} · {item.pack_id[:30]}"
            choices.append(
                app_commands.Choice(
                    name=item.name[: 100 - len(suffix)] + suffix,
                    value=shop_catalog.item_choice_value(item),
                )
            )
        return choices

    @app_commands.command(name="sell", description="Sell items from your Foundry inventory at half catalog price.")
    @app_commands.autocomplete(item=removal_choices)
    @app_commands.describe(amount="Number of copies to sell", comment="Optional comment for the ledger and Foundry")
    async def sell(
        self, interaction: discord.Interaction, item: str, amount: Amount = 1, comment: Comment | None = None
    ) -> None:
        """Preview a sale using the active character's live inventory."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        await interaction.response.defer()
        try:
            async with sale_client() as client, async_session_maker() as session:
                offered = await sales.quote(session, client.inventory, interaction.user.id, item, amount)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        name = discord.utils.escape_markdown(offered.name[:200])
        await interaction.followup.send(
            f"**{amount:,} x {name}** · Catalog price {offered.unit_price:,} credits each\n"
            f"Sale payout: **{offered.payout:,} credits** after Foundry removes the items.",
            view=SellConfirmation(interaction, offered, comment),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="buy", description="Preview and confirm an equipment purchase.")
    @app_commands.autocomplete(item=item_choices)
    @app_commands.describe(amount="Number of copies to buy", comment="Optional comment for the ledger and Foundry")
    async def buy(
        self, interaction: discord.Interaction, item: str, amount: Amount = 1, comment: Comment | None = None
    ) -> None:
        """Quote a catalog item without charging the player."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                character = await ledger.active_character(session, interaction.user.id)
                offered = await purchases.quote(session, character, item_choice=item, quantity=amount)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        name = discord.utils.escape_markdown(offered.item_name[:200])
        await interaction.followup.send(
            f"**{amount:,} x {name}** · {offered.rarity.capitalize()} · {offered.unit_price:,} credits each\n"
            f"Total: **{offered.total:,} credits + {offered.downtime} DT** (DT per purchase)\n"
            f"Available: **{character.credits:,} credits + {character.downtime:,} DT**",
            view=BuyConfirmation(interaction, offered, comment),
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    """Register purchase and sale commands."""
    await bot.add_cog(ShoppingCog())
