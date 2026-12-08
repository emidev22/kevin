"""Close or revive characters and reconcile their Foundry folders."""

from __future__ import annotations

from datetime import UTC, datetime
from secrets import token_hex
from typing import TYPE_CHECKING

from sqlmodel import col, select

from src.application.campaign_access import can_review, lock_member
from src.config import settings
from src.integrations.foundry import APIError, FoundryClient, FoundryClientError
from src.models.character import Character, CharacterStatus
from src.models.player import Player
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.integrations.foundry.models import Folder

FOLDER_NAME = "Retired"
CLOSED_STATUSES = (CharacterStatus.RETIRED, CharacterStatus.DECEASED)


class FolderMoveError(RuntimeError):
    """Foundry does not match the character's saved folder information."""


async def retire(
    session: AsyncSession, discord_id: int, guild_id: int | None, role_ids: set[int], *, deceased: bool
) -> tuple[str, bool]:
    """Save the campaign status before attempting the Foundry folder move."""
    if not can_review(guild_id, role_ids):
        return "GM access required.", False
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    active = await PlayerService.get_active_character(session, player.id) if player else None
    if player is None or active is None:
        return "This member has no active character.", False

    status = CharacterStatus.DECEASED if deceased else CharacterStatus.RETIRED
    message = "Character marked deceased." if deceased else "Character retired."
    return await save_status(session, active, player, status, message)


async def revivable_characters(session: AsyncSession, discord_id: int, name: str) -> list[Character]:
    """Find retired and deceased characters belonging to one Discord member."""
    result = await session.exec(
        select(Character)
        .join(Player, col(Character.player_id) == Player.id)
        .where(
            Player.discord_id == discord_id,
            col(Character.status).in_(CLOSED_STATUSES),
            col(Character.name).icontains(name, autoescape=True),
        )
        .order_by(col(Character.created_at).desc(), col(Character.id))
        .limit(25)
    )
    return list(result.all())


async def revive(
    session: AsyncSession, discord_id: int, character_id: UUID, guild_id: int | None, role_ids: set[int]
) -> tuple[str, bool]:
    """Restore an existing character without changing its actor or ledger identity."""
    if not can_review(guild_id, role_ids):
        return "GM access required.", False
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    character = await session.get(Character, character_id)
    if (
        character is None
        or player is None
        or character.player_id != player.id
        or character.status not in CLOSED_STATUSES
    ):
        return "Select a retired or deceased character belonging to that player.", False
    if await PlayerService.get_active_character(session, player.id):
        return "That player already has an active character.", False
    return await save_status(session, character, player, CharacterStatus.ACTIVE, "Character revived.")


async def save_status(
    session: AsyncSession, character: Character, player: Player, status: CharacterStatus, message: str
) -> tuple[str, bool]:
    """Save the transition and queue the folder move before contacting Foundry."""
    character.status = status
    character.foundry_folder_move_pending = bool(character.foundry_actor_id)
    character.foundry_folder_move_attempt_at = None
    character.foundry_folder_move_error = None
    if character.foundry_folder_move_pending and status in CLOSED_STATUSES and not player.foundry_retired_folder_id:
        player.foundry_retired_folder_id = token_hex(8)
    await session.commit()
    if character.foundry_folder_move_pending:
        if await move_actor(session, character.id, player.discord_id, expected_status=status):
            destination = "main Foundry folder" if status == CharacterStatus.ACTIVE else "Retired folder"
            return message + f" The actor is in the player's {destination}.", False
        return message + " The Foundry move is queued.", True
    return message, False


async def due_folder_moves(session: AsyncSession, before: datetime) -> list[tuple[UUID, int]]:
    """Look up previously queued moves with the required Foundry links."""
    checked = col(Character.foundry_folder_move_attempt_at)
    rows = await session.exec(
        select(Character.id, Player.discord_id)
        .select_from(Character)
        .join(Player, col(Character.player_id) == Player.id)
        .where(
            col(Character.foundry_folder_move_pending).is_(True),
            col(Character.foundry_actor_id).is_not(None),
            col(Player.foundry_user_id).is_not(None),
            col(Player.foundry_folder_id).is_not(None),
            checked.is_(None) | (checked < before),
        )
        .order_by(checked.asc().nulls_first(), col(Character.created_at), col(Character.id))
        .limit(10)
    )
    return [(character_id, member_id) for character_id, member_id in rows.all()]


async def move_actor(
    session: AsyncSession,
    character_id: UUID,
    discord_id: int,
    *,
    before: datetime | None = None,
    expected_status: CharacterStatus | None = None,
) -> bool:
    """Move the actor to the folder for its current status."""
    if not settings.FOUNDRY_MIDDLEWARE_URL:
        return False
    await lock_member(session, discord_id)
    character = await session.get(Character, character_id, populate_existing=True)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if (
        character is None
        or player is None
        or character.player_id != player.id
        or (expected_status is not None and character.status != expected_status)
        or not character.foundry_actor_id
        or not player.foundry_user_id
        or not player.foundry_folder_id
    ):
        return False
    if not character.foundry_folder_move_pending:
        return True
    checked = character.foundry_folder_move_attempt_at
    if before is not None and checked is not None and checked >= before:
        return False

    character.foundry_folder_move_attempt_at = datetime.now(UTC)
    try:
        async with FoundryClient(
            settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
        ) as client:
            actor = await client.actors.get(character.foundry_actor_id)
            if actor.id != character.foundry_actor_id or actor.ownership.get(player.foundry_user_id) != 3:
                raise FolderMoveError("Unexpected Foundry actor ID or ownership")
            folder_id = player.foundry_folder_id
            if character.status in CLOSED_STATUSES:
                folder_id = (await retired_folder(client, player)).id
            if actor.folder_id != folder_id:
                moved = await client.actors.move(actor.id, folder_id)
                if moved.id != actor.id or moved.folder_id != folder_id:
                    raise FolderMoveError("Foundry did not confirm the actor move")
    except (FoundryClientError, FolderMoveError) as exc:
        if isinstance(exc, APIError):
            character.foundry_folder_move_error = f"Starforge HTTP {exc.status_code} ({exc.code})"
        else:
            character.foundry_folder_move_error = str(exc) if isinstance(exc, FolderMoveError) else type(exc).__name__
        await session.commit()
        return False

    character.foundry_folder_move_pending = False
    character.foundry_folder_move_error = None
    await session.commit()
    return True


async def retired_folder(client: FoundryClient, player: Player) -> Folder:
    """Reuse the player's existing Retired folder or create it at the reserved ID."""
    folder_id = player.foundry_retired_folder_id
    if folder_id is None:
        raise FolderMoveError("No Retired folder ID was reserved")
    folder = None
    try:
        folder = await client.folders.get(folder_id)
    except APIError as exc:
        if exc.code != "not_found":
            raise
    if folder is None:
        matches = [
            candidate
            for candidate in await client.folders.list()
            if candidate.name == FOLDER_NAME and candidate.parent_id == player.foundry_folder_id
        ]
        if len(matches) > 1:
            raise FolderMoveError("Multiple Retired folders exist under the player's Foundry folder")
        if matches:
            folder = matches[0]
        else:
            folder = await client.folders.create(name=FOLDER_NAME, parent_id=player.foundry_folder_id, id=folder_id)
            if folder.id != folder_id:
                raise FolderMoveError("Unexpected Foundry folder ID")
    if folder.name != FOLDER_NAME or folder.parent_id != player.foundry_folder_id:
        raise FolderMoveError("The Retired folder is outside the player's Foundry folder or has a different name")
    player.foundry_retired_folder_id = folder.id
    return folder
