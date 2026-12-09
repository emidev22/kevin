"""Review applications and reconcile Foundry setup by durable document ID."""

from __future__ import annotations

from datetime import UTC, datetime
from secrets import token_hex
from typing import TYPE_CHECKING, Any

from sqlmodel import col, select

from src.application.campaign_access import can_review, lock_member
from src.config import settings
from src.integrations.foundry import APIError, FoundryClient, FoundryClientError
from src.models.character import Character
from src.models.player import Player
from src.models.registration import Registration
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession


PROVISIONED = "Foundry setup is complete."
ALREADY_PROVISIONED = "Foundry setup is already complete."
PROVISIONING_DEFERRED = "Foundry setup is pending. Kevin will retry in the background."


async def pending_applications(session: AsyncSession, *, limit: int = 15) -> list[Registration]:
    """Return the oldest player applications awaiting review."""
    result = await session.exec(
        select(Registration)
        .where(Registration.state == "pending", col(Registration.is_character).is_(False))
        .order_by(col(Registration.created_at))
        .limit(limit)
    )
    return list(result.all())


async def apply(session: AsyncSession, discord_id: int, name: str, *, auto_approve: bool = False) -> str:
    """Record a player application for a member."""
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    pending = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            Registration.state == "pending",
            col(Registration.is_character).is_(False),
        )
    )
    application = pending.first()
    if player or (application and not auto_approve):
        return "You already have a player record or pending application."
    if application is None:
        application = Registration(discord_id=discord_id, name=name)
        session.add(application)
    if auto_approve:
        cohort = await CohortService.get_default_cohort(session)
        if cohort is None:
            raise RuntimeError("Default Vanguard cohort is missing")
        session.add(Player(discord_id=discord_id, player_name=application.name, cohort_id=cohort.id, is_gm=True))
        application.foundry_user_id = token_hex(8)
        application.foundry_folder_id = token_hex(8)
        application.state = "approved"
    await session.commit()
    return "Application approved." if auto_approve else "Application submitted for GM review."


class CharacterSetupError(ValueError):
    """Character registration needs an existing player or working Foundry setup."""


async def register_character(session: AsyncSession, discord_id: int, name: str) -> Character:
    """Create a named Foundry actor and register the active character automatically."""
    await lock_member(session, discord_id)
    player = await PlayerService.get_by_discord_id(session, discord_id)
    if player is None:
        raise CharacterSetupError("Register as a player first.")
    if await PlayerService.get_active_character(session, player.id):
        raise CharacterSetupError("Retire your active character before registering another.")
    if not player.foundry_user_id or not player.foundry_folder_id:
        raise CharacterSetupError("Ask a GM to finish your Foundry player setup, then rerun /register character.")
    if not settings.FOUNDRY_MIDDLEWARE_URL or not settings.FOUNDRY_ACCESS_URL:
        raise CharacterSetupError("Foundry is unconfigured. Rerun /register character once setup is complete.")

    result = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            col(Registration.is_character).is_(True),
            col(Registration.state).in_(("provisioning", "draft", "pending")),
        )
    )
    application = result.one_or_none()
    if application is None:
        application = Registration(discord_id=discord_id, name=name, is_character=True, state="provisioning")
        session.add(application)
    if application.foundry_actor_id is None:
        application.foundry_actor_id = token_hex(8)
    application.state = "provisioning"
    application_id = application.id
    await session.commit()

    # An interrupted request can resume with the same actor ID.
    await lock_member(session, discord_id)
    application = await session.get(Registration, application_id, populate_existing=True)
    if application is None or application.state != "provisioning":
        raise CharacterSetupError("This registration has already finished. Check /status.")
    if await PlayerService.get_active_character(session, player.id):
        raise CharacterSetupError("Retire your active character before registering another.")
    async with FoundryClient(settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()) as client:
        actor_id = await ensure_actor(client, application, player)
    record = Character(
        player_id=player.id, cohort_id=player.cohort_id, name=application.name, foundry_actor_id=actor_id
    )
    session.add(record)
    await session.flush()
    application.character_id = record.id
    application.provisioned = True
    application.state = "registered"
    await session.commit()
    return record


async def review(
    session: AsyncSession,
    discord_id: int,
    reviewer_id: int,
    guild_id: int | None,
    role_ids: set[int],
    *,
    is_gm: bool,
    reason: str | None = None,
    application_id: UUID | None = None,
) -> str:
    """Record a review and assign stable document IDs before any external call."""
    if not can_review(guild_id, role_ids) or reviewer_id == discord_id:
        return "You cannot review this application."
    await lock_member(session, discord_id)
    result = await session.exec(
        select(Registration).where(
            Registration.discord_id == discord_id,
            Registration.state == "pending",
            col(Registration.is_character).is_(False),
        )
    )
    application = result.one_or_none()
    if application is None or (application_id is not None and application.id != application_id):
        return "There is no pending application for that member."
    application.reviewer_id = reviewer_id
    if reason is not None:
        application.state = "rejected"
        application.reason = reason
        await session.commit()
        return "Application rejected."
    cohort = await CohortService.get_default_cohort(session)
    if cohort is None:
        raise RuntimeError("Default Vanguard cohort is missing")
    session.add(Player(discord_id=discord_id, player_name=application.name, cohort_id=cohort.id, is_gm=is_gm))
    application.foundry_user_id, application.foundry_folder_id = token_hex(8), token_hex(8)
    application.state = "approved"
    await session.commit()
    return "Application approved."


async def queue_missing_player_setups(session: AsyncSession) -> None:
    """Reserve Foundry IDs for previously approved players missing player setup."""
    result = await session.exec(
        select(Registration, Player)
        .join(Player, col(Registration.discord_id) == col(Player.discord_id))
        .where(
            Registration.state == "approved",
            col(Registration.is_character).is_(False),
            col(Registration.foundry_user_id).is_(None) | col(Registration.foundry_folder_id).is_(None),
        )
        .with_for_update(of=Registration)
    )
    for application, player in result.all():
        application.foundry_user_id = application.foundry_user_id or player.foundry_user_id or token_hex(8)
        application.foundry_folder_id = application.foundry_folder_id or player.foundry_folder_id or token_hex(8)
        if not player.foundry_user_id or not player.foundry_folder_id:
            application.provisioned = False
            application.provision_last_attempt_at = None
    await session.commit()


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
            col(Registration.state).in_(("approved", "registered") if character else ("approved",)),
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
        return ALREADY_PROVISIONED
    if await provision_documents(session, application, player, active):
        return PROVISIONED
    if not settings.FOUNDRY_MIDDLEWARE_URL or not settings.FOUNDRY_ACCESS_URL:
        return "Foundry setup is pending. The integration URLs are missing."
    if character:
        return "Foundry actor setup is pending. Use /register retry with character enabled."
    return PROVISIONING_DEFERRED


def record_provision_attempt(application: Registration) -> None:
    """Record when the last external provisioning attempt began."""
    application.provision_attempts += 1
    application.provision_last_attempt_at = datetime.now(UTC)


async def record_provision_failure(session: AsyncSession, application: Registration, error: Exception) -> None:
    """Save a diagnostic without retaining upstream messages or credentials."""
    application.provision_error = (
        f"Starforge HTTP {error.status_code} ({error.code})" if isinstance(error, APIError) else type(error).__name__
    )
    await session.commit()


async def provision_documents(
    session: AsyncSession, application: Registration, player: Player, active: Character | None = None
) -> bool:
    """Reconcile approved Foundry documents while holding the member lock."""
    record_provision_attempt(application)
    if not settings.FOUNDRY_MIDDLEWARE_URL or not settings.FOUNDRY_ACCESS_URL:
        application.provision_error = "Foundry integration URLs are missing."
        await session.commit()
        return False
    try:
        async with FoundryClient(
            settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()
        ) as client:
            if active is not None:
                active.foundry_actor_id = await ensure_actor(client, application, player)
            else:
                if not application.foundry_user_id or not application.foundry_folder_id:
                    raise RuntimeError("Foundry account or folder ID is missing")
                user = await ensure(client.users, application.foundry_user_id, name=application.name)
                folder = await ensure(client.folders, application.foundry_folder_id, name=application.name)
                if (
                    user.role != 1
                    or user.id != application.foundry_user_id
                    or folder.id != application.foundry_folder_id
                ):
                    raise RuntimeError("Unexpected Foundry account or folder")
                player.foundry_user_id = user.id
                player.foundry_folder_id = folder.id
    except (FoundryClientError, RuntimeError) as exc:
        await record_provision_failure(session, application, exc)
        return False
    application.provisioned = True
    application.provision_error = None
    await session.commit()
    return True


async def due_player_setups(session: AsyncSession, before: datetime) -> list[UUID]:
    """Find approved player records with outstanding Foundry setup."""
    checked = col(Registration.provision_last_attempt_at)
    candidates = await session.exec(
        select(Registration.id)
        .where(
            col(Registration.is_character).is_(False),
            Registration.state == "approved",
            col(Registration.provisioned).is_(False),
            col(Registration.foundry_user_id).is_not(None),
            col(Registration.foundry_folder_id).is_not(None),
            checked.is_(None) | (checked < before),
        )
        .order_by(checked.asc().nulls_first(), col(Registration.created_at))
        .limit(10)
    )
    return list(candidates.all())


async def retry_player_setup(session: AsyncSession, registration_id: UUID, before: datetime) -> Registration | None:
    """Retry an approved application without a Discord interaction."""
    application = await session.get(Registration, registration_id)
    if application is None:
        return None
    await lock_member(session, application.discord_id)
    application = await session.get(Registration, registration_id, populate_existing=True)
    if (
        application is None
        or application.is_character
        or application.state != "approved"
        or application.provisioned
        or not application.foundry_user_id
        or not application.foundry_folder_id
        or (application.provision_last_attempt_at and application.provision_last_attempt_at >= before)
    ):
        return None
    player = await PlayerService.get_by_discord_id(session, application.discord_id)
    if player is not None and await provision_documents(session, application, player):
        return application
    return None


async def ensure(collection: Any, document_id: str, **values: str) -> Any:
    """Fetch or create a Foundry document at its reserved ID."""
    try:
        return await collection.get(document_id)
    except APIError as exc:
        if exc.code != "not_found":
            raise
    return await collection.create(id=document_id, **values)


async def ensure_actor(client: FoundryClient, application: Registration, player: Player) -> str:
    """Create or recover the actor and verify its identity and access."""
    if not application.foundry_actor_id or not player.foundry_folder_id or not player.foundry_user_id:
        raise RuntimeError("Foundry actor, folder, or owner ID is missing")
    actor = await ensure(
        client.actors,
        application.foundry_actor_id,
        name=application.name,
        folder_id=player.foundry_folder_id,
        owner_id=player.foundry_user_id,
    )
    if (
        actor.id != application.foundry_actor_id
        or actor.folder_id != player.foundry_folder_id
        or actor.ownership.get(player.foundry_user_id) != 3
    ):
        raise RuntimeError("Unexpected Foundry actor ID, ownership, or folder")
    return actor.id
