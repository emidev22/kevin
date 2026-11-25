"""Review applications and reconcile Foundry setup by durable document ID."""

from __future__ import annotations

from secrets import token_hex
from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from sqlmodel import select

from src.config import settings
from src.models.character import Character, CharacterStatus
from src.models.player import Player
from src.models.registration import Registration
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


async def lock_member(session: AsyncSession, discord_id: int) -> None:
    """Serialize decisions and provisioning for one applicant."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:member)"), {"member": discord_id})


def can_review(guild_id: int | None, role_ids: set[int]) -> bool:
    """Authorize campaign review using configured guild and GM roles."""
    return bool(
        guild_id and guild_id == settings.DISCORD_GUILD_ID and role_ids.intersection(settings.DISCORD_GM_ROLE_IDS)
    )


async def apply(session: AsyncSession, discord_id: int, name: str, *, character: bool = False) -> str:
    """Record a private application for a member."""
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if character and player is None:
        return "Register as a player first."
    if character and player is not None and await PlayerService.get_active_character(session, player.id):
        return "Retire your active character before applying for another."
    pending = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            Registration.state == "pending",
            Registration.is_character == character,
        )
    )
    if (player and not character) or pending.first():
        return "You already have a player record or pending application."
    session.add(Registration(discord_id=discord_id, name=name, is_character=character))
    await session.commit()
    return "Application submitted for GM review."


async def review(
    session: AsyncSession,
    discord_id: int,
    reviewer_id: int,
    guild_id: int | None,
    role_ids: set[int],
    *,
    is_gm: bool,
    reason: str | None = None,
    character: bool = False,
) -> str:
    """Record a review and assign stable document IDs before any external call."""
    if not can_review(guild_id, role_ids) or reviewer_id == discord_id:
        return "You cannot review this application."
    await lock_member(session, discord_id)
    result = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            Registration.state == "pending",
            Registration.is_character == character,
        )
    )
    application = result.one_or_none()
    if application is None:
        return "There is no pending application for that member."
    application.reviewer_id = reviewer_id
    if reason is not None:
        application.state = "rejected"
        application.reason = reason
        await session.commit()
        return "Application rejected."
    if character:
        player = await PlayerService.get_by_discord_id(session, discord_id)
        if player is None or await PlayerService.get_active_character(session, player.id):
            return "Character approval requires a registered player with no active character."
        record = Character(player_id=player.id, cohort_id=player.cohort_id, name=application.name)
        session.add(record)
        await session.flush()
        application.character_id = record.id
        application.foundry_actor_id = token_hex(8)
    else:
        cohort = await CohortService.get_default_cohort(session)
        if cohort is None:
            raise RuntimeError("Default Vanguard cohort is missing")
        session.add(Player(discord_id=discord_id, player_name=application.name, cohort_id=cohort.id, is_gm=is_gm))
        if not is_gm:
            application.foundry_user_id, application.foundry_folder_id = token_hex(8), token_hex(8)
    application.state = "approved"
    await session.commit()
    return "Application approved."


async def provision(
    session: AsyncSession, discord_id: int, guild_id: int | None, role_ids: set[int], *, character: bool = False
) -> str:
    """Resume Foundry account setup after an approval or interrupted request."""
    if not can_review(guild_id, role_ids):
        return "You cannot provision this member."
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if player is None:
        return "This member has no Foundry setup request."
    active = await PlayerService.get_active_character(session, player.id) if character else None
    if character and active is None:
        return "This member has no active character."
    result = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            Registration.state == "approved",
            Registration.is_character == character,
            Registration.character_id == (active.id if active else None),
        )
    )
    application = result.one_or_none()
    if application is None or (not character and application.foundry_user_id is None):
        return "This member has no Foundry setup request."
    if character and (not player.foundry_user_id or not player.foundry_folder_id):
        return "Actor setup is pending. Complete player Foundry setup first."
    if application.provisioned:
        return "Foundry setup is complete."
    if not settings.FOUNDRY_MIDDLEWARE_URL or not settings.FOUNDRY_ACCESS_URL:
        return "Foundry setup is pending. The integration URLs are missing."
    try:
        from kevin_foundry import APIError, FoundryClient
    except ImportError:
        return "Foundry setup is pending. The Foundry SDK is missing."

    async def ensure(collection: Any, document_id: str, **values: str) -> Any:
        try:
            return await collection.get(document_id)
        except APIError as exc:
            if exc.code != "not_found":
                raise
        return await collection.create(id=document_id, **values)

    async with FoundryClient(settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()) as client:
        if active is not None:
            actor = await ensure(
                client.actors,
                application.foundry_actor_id,
                name=application.name,
                folder_id=player.foundry_folder_id,
                owner_id=player.foundry_user_id,
            )
            if actor.folder_id != player.foundry_folder_id or actor.ownership.get(player.foundry_user_id) != 3:
                raise RuntimeError("Unexpected Foundry actor ownership or folder")
            active.foundry_actor_id = actor.id
        else:
            user = await ensure(client.users, application.foundry_user_id, name=application.name)
            folder = await ensure(client.folders, application.foundry_folder_id, name=application.name)
            if user.role != 1:
                raise RuntimeError("Unexpected Foundry player role")
            player.foundry_user_id = user.id
            player.foundry_folder_id = folder.id
    application.provisioned = True
    await session.commit()
    return "Foundry setup is complete."


async def retire(
    session: AsyncSession, discord_id: int, guild_id: int | None, role_ids: set[int], *, deceased: bool
) -> str:
    """Close the current character while preserving its campaign history."""
    if not can_review(guild_id, role_ids):
        return "GM access required."
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    active = await PlayerService.get_active_character(session, player.id) if player else None
    if active is None:
        return "This member has no active character."
    active.status = CharacterStatus.DECEASED if deceased else CharacterStatus.RETIRED
    await session.commit()
    return "Character marked deceased." if deceased else "Character retired."
