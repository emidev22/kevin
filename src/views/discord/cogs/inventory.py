"""Inventory requests and delivery status in Discord."""

from __future__ import annotations

import asyncio
import io
from collections import Counter
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Literal

import discord
from discord import app_commands
from discord.ext import commands
from pydantic import ValidationError

from src.application import inventory_delivery, ledger, shop_catalog
from src.config import settings
from src.database import async_session_maker
from src.integrations.foundry import FoundryClient, FoundryClientError
from src.utils import log
from src.views.discord.character_ledgers import try_publish_inventory_receipt
from src.views.discord.inventory_handoff import handoff_delivery
from src.views.discord.permissions import roles

if TYPE_CHECKING:
    from src.integrations.foundry.models import Item
    from src.models.inventory_delivery import InventoryDelivery


class DescriptionText(HTMLParser):
    """Keep the text and paragraph breaks from Foundry item descriptions."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        """Collect decoded text."""
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Separate blocks and list entries."""
        if tag in {"p", "br", "li", "div", "tr", "hr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")


def item_details(item: Item) -> tuple[discord.Embed, str | None]:
    """Show the stored price and preserve long descriptions as a text attachment."""
    price = item.price or {}
    value = price.get("value")
    cost = "Unavailable"
    if isinstance(value, dict) and value:
        cost = " + ".join(f"{count} {unit}" for unit, count in value.items())
        if price.get("per", 1) != 1:
            cost += f" per {price['per']}"
    metadata = [
        f"Type: {item.type}",
        f"Quantity: {item.quantity if item.quantity is not None else 'Unknown'}",
        f"Level: {item.level if item.level is not None else 'Unknown'}",
        f"Rarity: {item.rarity or 'Unknown'}",
        f"Price: {cost}",
    ]
    parser = DescriptionText()
    parser.feed(item.description or "")
    parser.close()
    description = "".join(parser.parts).strip() or "No description available."
    text = discord.utils.escape_markdown(description)
    extra = None
    if len(text) > 4096:
        extra = description
        text = "See the attached description."
    embed = discord.Embed(title=item.name[:256], description=text)
    embed.add_field(name="Item details", value="\n".join(metadata)[:1024])
    return embed, extra


def delivery_line(delivery: InventoryDelivery) -> str:
    """Summarize a delivery for Discord responses."""
    item = discord.utils.escape_markdown((delivery.item_name or delivery.item_ref)[:100])
    action = "Add" if delivery.kind == "add_item" else "Remove"
    detail = f" · {discord.utils.escape_markdown(delivery.last_error[:80])}" if delivery.last_error else ""
    return f"{action} {delivery.quantity} x {item} · **{delivery.status}**{detail}"


def inventory_pages(items: list[Item]) -> list[str]:
    """Format a Foundry inventory into Discord-sized pages."""
    lines = []
    for item in sorted(items, key=lambda entry: (entry.name.casefold(), entry.id)):
        name = discord.utils.escape_markdown(item.name[:128])
        details = [f"Qty {item.quantity}" if item.quantity is not None else "Qty unavailable", item.type]
        if item.level is not None:
            details.append(f"Level {item.level}")
        if item.rarity:
            details.append(item.rarity)
        lines.append(f"• **{name}** · " + " · ".join(discord.utils.escape_markdown(part[:40]) for part in details))

    pages: list[str] = []
    current = ""
    for line in lines:
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > 1700:
            pages.append(current)
            current = line
        else:
            current = candidate
    if current:
        pages.append(current)
    return pages or ["No items in this Foundry inventory."]


class InventoryPages(discord.ui.View):
    """Navigate a public snapshot of a character's Foundry inventory."""

    def __init__(self, character_name: str, items: list[Item]) -> None:
        super().__init__(timeout=180)
        self.character_name = discord.utils.escape_markdown(character_name[:100])
        self.items = items
        self.pages = inventory_pages(items)
        self.index = 0
        self.update_buttons()

    def update_buttons(self) -> None:
        """Enable only the page transitions available from the current page."""
        self.previous.disabled = self.index == 0
        self.next_page.disabled = self.index == len(self.pages) - 1

    def content(self) -> str:
        """Render the active page with character and inventory context."""
        count = len(self.items)
        total = f"{count} entry" if count == 1 else f"{count} entries"
        return (
            f"**{self.character_name} · Foundry inventory** · {total} · "
            f"Page {self.index + 1}/{len(self.pages)}\n{self.pages[self.index]}"
        )

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the previous inventory page."""
        self.index -= 1
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the next inventory page."""
        self.index += 1
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )


async def removal_choices(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Suggest items from the selected character's live Foundry inventory."""
    if not settings.FOUNDRY_MIDDLEWARE_URL:
        return []
    player = getattr(interaction.namespace, "player", None)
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

class InventoryCog(commands.GroupCog, group_name="inventory", group_description="Track Foundry inventory deliveries"):
    """View Foundry inventory and submit tracked delivery requests."""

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
            suffix = f" · {level}"
            if variants[item.name, item.level, item.pack_id] > 1:
                suffix += f" · {item.uuid[-8:]}"
            choices.append(
                app_commands.Choice(
                    name=item.name[: 100 - len(suffix)] + suffix,
                    value=shop_catalog.item_choice_value(item),
                )
            )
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
        await interaction.response.defer()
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
            await interaction.followup.send(message)
            return

        interaction.client.dispatch("campaign_work_added")
        if interaction.guild is not None and self.bot.user is not None:
            await try_publish_inventory_receipt(interaction.guild, self.bot.user.id, delivery.id)

        delivery = await handoff_delivery(delivery.id) or delivery
        await interaction.followup.send(
            f"{delivery_line(delivery)}\nUse `/inventory deliveries` to check its progress.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="check", description="Inspect an item in your active character's Foundry inventory.")
    @app_commands.autocomplete(item=removal_choices)
    async def check(self, interaction: discord.Interaction, item: str) -> None:
        """Read the selected embedded item from the caller's active actor."""
        await interaction.response.defer()
        try:
            inventory_delivery.require_campaign_guild(interaction.guild_id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, interaction.user.id)
            if not character.foundry_actor_id or not settings.FOUNDRY_MIDDLEWARE_URL:
                raise ledger.LedgerError("Your linked Foundry inventory is unavailable.")
            if len(item) != 16 or not item.isascii() or not item.isalnum():
                raise ledger.LedgerError("Choose an item from your inventory suggestions.")
            async with FoundryClient(
                settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
            ) as client:
                entry = await client.inventory.get(character.foundry_actor_id, item)
        except (inventory_delivery.DeliveryError, ledger.LedgerError) as exc:
            await interaction.followup.send(str(exc))
            return
        except FoundryClientError:
            await interaction.followup.send("Could not read this item. Check /inventory view and try again.")
            return
        embed, extra = item_details(entry)
        embed.set_footer(text=character.name[:100])
        mentions = discord.AllowedMentions.none()
        if extra:
            attachment = discord.File(io.BytesIO(extra.encode()), filename="description.txt")
            await interaction.followup.send(embed=embed, file=attachment, allowed_mentions=mentions)
        else:
            await interaction.followup.send(embed=embed, allowed_mentions=mentions)

    @app_commands.command(name="view", description="View a character's current Foundry inventory.")
    @app_commands.describe(player="Target player. Defaults to you; only GMs can view another player's inventory.")
    async def view(self, interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        """Display the selected active character's live Foundry inventory."""
        owner_id = player.id if player else interaction.user.id
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner_id)
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc))
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner_id)
        except ledger.LedgerError as exc:
            await interaction.followup.send(str(exc))
            return
        if not character.foundry_actor_id:
            await interaction.followup.send("That character does not have a linked Foundry actor.")
            return
        if not settings.FOUNDRY_MIDDLEWARE_URL:
            await interaction.followup.send(
                "Foundry inventory is unavailable because the middleware is not configured."
            )
            return
        try:
            async with asyncio.timeout(10):
                async with FoundryClient(
                    settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
                ) as client:
                    items = await client.inventory.list(character.foundry_actor_id)
        except (FoundryClientError, TimeoutError) as exc:
            log.warning("Foundry inventory read failed ({})", type(exc).__name__)
            await interaction.followup.send("Could not read Foundry inventory right now. Try again shortly.")
            return

        view = InventoryPages(character.name, items)
        if len(view.pages) > 1:
            await interaction.followup.send(
                view.content(), view=view, allowed_mentions=discord.AllowedMentions.none()
            )
        else:
            await interaction.followup.send(view.content(), allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="deliveries", description="Show recent deliveries for an active character.")
    async def deliveries(self, interaction: discord.Interaction, player: discord.Member | None = None) -> None:
        """Show a player's own deliveries or let a GM inspect another player's."""
        owner_id = player.id if player else interaction.user.id
        try:
            ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, owner_id)
            async with async_session_maker() as session:
                character = await ledger.active_character(session, owner_id)
                deliveries = await inventory_delivery.recent_deliveries(session, character.id)
        except ledger.LedgerError as exc:
            await interaction.response.send_message(str(exc))
            return
        await interaction.response.send_message(
            "\n".join(map(delivery_line, deliveries)) or "No inventory deliveries for this character.",
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    """Install inventory delivery commands."""
    await bot.add_cog(InventoryCog(bot))
