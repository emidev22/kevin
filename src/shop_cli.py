"""Operator commands for Kevin's Foundry-backed Shop Catalog."""

import asyncio
import json
from pathlib import Path

import click

from src.application.shop_catalog import (
    DEFAULT_PACK,
    ShopSyncError,
    ShopSyncResult,
    get_image,
    get_item,
    search_items,
    sync_packs,
)
from src.integrations.foundry import APIError, FoundryClient, FoundryClientError


@click.group()
def cli() -> None:
    """Refresh and query Kevin's Foundry-backed Shop Catalog."""


@cli.command("sync")
@click.option("--pack", "pack_ids", multiple=True, default=(DEFAULT_PACK,), show_default=True)
def sync(pack_ids: tuple[str, ...]) -> None:
    """Refresh equipment metadata for the selected packs."""

    async def run() -> ShopSyncResult:
        from src.config import settings
        from src.database import async_session_maker

        if not settings.FOUNDRY_MIDDLEWARE_URL or not settings.FOUNDRY_API_KEY.get_secret_value():
            raise click.ClickException("Configure Kevin's Starforge URL and API key first")
        async with (
            async_session_maker() as session,
            FoundryClient(
                settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value(), timeout=25
            ) as client,
        ):
            return await sync_packs(session, client, pack_ids)

    try:
        result = asyncio.run(run())
    except APIError as error:
        raise click.ClickException(f"Starforge returned HTTP {error.status_code} ({error.code})") from None
    except FoundryClientError as error:
        raise click.ClickException(f"Starforge request failed ({type(error).__name__})") from None
    except ShopSyncError as error:
        raise click.ClickException(str(error)) from None
    for pack_id, count in result.pack_counts.items():
        click.echo(f"{pack_id}: {count} listed equipment items")
    click.echo(f"Images cached: {result.images}. Missing at source: {result.missing_images}.")


@cli.command("search")
@click.argument("name", default="")
@click.option("--limit", type=click.IntRange(1, 100), default=20, show_default=True)
def search(name: str, limit: int) -> None:
    """Search cached equipment by name and print matching records as JSON."""

    async def run() -> None:
        from src.database import async_session_maker

        async with async_session_maker() as session:
            rows = await search_items(session, name, limit=limit)
            click.echo(json.dumps([row.model_dump(mode="json") for row in rows], indent=2))

    asyncio.run(run())


@cli.command("show")
@click.argument("item_uuid")
def show(item_uuid: str) -> None:
    """Show one listed shop item by its exact Foundry UUID."""

    async def run() -> None:
        from src.database import async_session_maker

        async with async_session_maker() as session:
            item = await get_item(session, item_uuid)
        if item is None:
            raise click.ClickException("No listed shop item for this Foundry UUID")
        click.echo(item.model_dump_json(indent=2))

    asyncio.run(run())


@cli.command("image")
@click.argument("item_uuid")
@click.argument("output", type=click.Path(path_type=Path, dir_okay=False))
def image(item_uuid: str, output: Path) -> None:
    """Save an item's cached image to a new local file."""

    async def run() -> None:
        from src.database import async_session_maker

        async with async_session_maker() as session:
            cached = await get_image(session, item_uuid)
        if cached is None:
            raise click.ClickException("No cached image for this item UUID")
        try:
            with output.open("xb") as stream:
                stream.write(cached.content)
        except OSError as error:
            raise click.ClickException(f"Could not write the image: {error.strerror}") from None
        click.echo(f"Saved {cached.media_type} ({len(cached.content)} bytes)")

    asyncio.run(run())


if __name__ == "__main__":
    cli()
