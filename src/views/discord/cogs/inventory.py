"""Inventory requests and delivery status in Discord."""

import asyncio
from collections import Counter
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands
from pydantic import ValidationError
from sqlmodel import col, select

from src.application import inventory_delivery, ledger, shop_catalog
from src.config import settings
from src.database import async_session_maker
from src.integrations.foundry import FoundryClient, FoundryClientError
from src.models.inventory_delivery import InventoryDelivery
from src.utils import log
from src.views.discord.character_ledgers import try_publish_inventory_receipt
from src.views.discord.cogs.registration import roles


def delivery_line(delivery: InventoryDelivery) -> str:
    """Summarize a delivery for private Discord responses."""
    item = discord.utils.escape_markdown((delivery.item_name or delivery.item_ref)[:100])
    action = "Add" if delivery.kind == "add_item" else "Remove"
    detail = f" · {discord.utils.escape_markdown(delivery.last_error[:80])}" if delivery.last_error else ""
    return f"{action} {delivery.quantity} x {item} · **{delivery.status}**{detail}"


class InventoryCog(commands.GroupCog, group_name="inventory", group_description="Track Foundry inventory deliveries"):
    """Submit inventory requests and expose recent delivery outcomes."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def catalog_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest exact catalog entries using equipment names."""
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID:
            return []
        async with async_session_maker() as session:
            items = await shop_catalog.search_items(session, current.strip(), limit=25)
        variants = Counter((item.name, item.level, item.pack_id) for item in items)
        choices = []
        for item in items:
            level = f"Level {item.level} · " if item.level is not None else ""
            suffix = f" · {level}{item.pack_id[:40]}"
            if variants[item.name, item.level, item.pack_id] > 1:
                suffix += f" · {item.uuid[-8:]}"
            choices.append(
                app_commands.Choice(
                    name=item.name[: 100 - len(suffix)] + suffix,
                    value=shop_catalog.item_choice_value(item),
                )
            )
        return choices

    async def removal_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest items from the selected character's live Foundry inventory."""
        if not settings.FOUNDRY_MIDDLEWARE_URL:
            return []
        player = interaction.namespace.player
        owner_id = player.id if player else interaction.user.id
        try:
            inventory_delivery.require_campaign_guild(interaction.guild_id)
            async with asyncio.timeout(2):
                async with async_session_maker() as session:
                    character = await ledger.active_character(session, owner_id)
                if not character.foundry_actor_id:
                    return []
                async with FoundryClient(
                    settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
                ) as client:
                    inventory = await client.inventory.list(character.foundry_actor_id)
        except inventory_delivery.DeliveryError, ledger.LedgerError, FoundryClientError, TimeoutError:
            return []

        term = current.strip().casefold()
        matches = sorted(
            (item for item in inventory if term in item.name.casefold()),
            key=lambda item: (not item.name.casefold().startswith(term), item.name.casefold(), item.id),
        )[:25]
        names = Counter(item.name for item in matches)
        choices = []
        for item in matches:
            suffix = f" · Qty {item.quantity}" if item.quantity is not None else ""
            if names[item.name] > 1:
                suffix += f" · {item.id[-8:]}"
            choices.append(app_commands.Choice(name=item.name[: 100 - len(suffix)] + suffix, value=item.id))
        return choices

    @app_commands.command(name="grant", description="Queue a Shop Catalog item for a character without a charge.")
    @app_commands.rename(item_uuid="item", note="comment")
    @app_commands.describe(
        item_uuid="Search the Shop Catalog by item name",
        player="Target player. Defaults to you.",
        note="Optional comment shown in Foundry inventory history",
    )
    @app_commands.autocomplete(item_uuid=catalog_choices)
    async def grant(
        self,
        interaction: discord.Interaction,
        item_uuid: str,
        quantity: app_commands.Range[int, 1, 2**31 - 1] = 1,
        note: app_commands.Range[str, 1, 500] | None = None,
        player: discord.Member | None = None,
    ) -> None:
        """Grant an item by its exact Foundry compendium UUID."""
        await self.submit(interaction, player, "add_item", item_uuid, quantity, note)

    @app_commands.command(name="remove", description="Queue removal of an item from a character's Foundry inventory.")
    @app_commands.rename(item_id="item", note="comment")
    @app_commands.describe(
        item_id="Search the character's Foundry inventory by name",
        player="Target player. Defaults to you.",
        note="Optional comment shown in Foundry inventory history",
    )
    @app_commands.autocomplete(item_id=removal_choices)
    async def remove(
        self,
        interaction: discord.Interaction,
        item_id: str,
        quantity: app_commands.Range[int, 1, 2**31 - 1] = 1,
        note: app_commands.Range[str, 1, 500] | None = None,
        player: discord.Member | None = None,
    ) -> None:
        """Remove an embedded item by its Foundry item ID."""
        await self.submit(interaction, player, "remove_item", item_id, quantity, note)

    async def submit(
        self,
        interaction: discord.Interaction,
        player: discord.Member | None,
        kind: Literal["add_item", "remove_item"],
        item_ref: str,
        quantity: int,
        note: str | None,
    ) -> None:
        """Save the request, then attempt to send it to Starforge."""
        await interaction.response.defer(ephemeral=True)
        try:
            async with async_session_maker() as session:
                delivery = await inventory_delivery.request(
                    session,
                    author_id=interaction.user.id,
                    owner_id=player.id if player else interaction.user.id,
                    guild_id=interaction.guild_id,
                    interaction_id=interaction.id,
                    kind=kind,
                    item_ref=item_ref.strip(),
                    quantity=quantity,
                    note=note,
                )
        except (inventory_delivery.DeliveryError, ledger.LedgerError, ValidationError) as exc:
            message = "Enter a valid Foundry item ID and quantity." if isinstance(exc, ValidationError) else str(exc)
            await interaction.followup.send(message, ephemeral=True)
            return

        interaction.client.dispatch("campaign_work_added")
        if interaction.guild is not None and self.bot.user is not None:
            await try_publish_inventory_receipt(interaction.guild, self.bot.user.id, delivery.id)

        if settings.FOUNDRY_MIDDLEWARE_URL:
            try:
                async with (
                    FoundryClient(
                        settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
                    ) as client,
                    async_session_maker() as session,
                ):
                    delivery = await inventory_delivery.reconcile(session, delivery.id, client.inventory) or delivery
            except Exception as exc:
                log.warning("Inventory delivery {} handoff deferred ({})", delivery.id, type(exc).__name__)
        await interaction.followup.send(
            f"{delivery_line(delivery)}\nUse `/inventory deliveries` to check its progress.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="deliveries", description="Show recent deliveries for an active character.")
    async def deliveries(self, interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        """Show a player's own deliveries or let a GM inspect another player's."""
        owner_id = player.id if player else interaction.user.id
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner_id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner_id)
                deliveries = (
                    await session.exec(
                        select(InventoryDelivery)
                        .where(InventoryDelivery.character_id == character.id)
                        .order_by(col(InventoryDelivery.created_at).desc())
                        .limit(6)
                    )
                ).all()
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.send_message(
            "\n".join(map(delivery_line, deliveries)) or "No inventory deliveries for this character.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    """Install inventory delivery commands."""
    await bot.add_cog(InventoryCog(bot))
