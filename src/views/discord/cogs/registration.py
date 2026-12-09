"""Player applications and GM review commands."""

from uuid import UUID

import discord
from discord import app_commands
from discord.ext import commands

from src.application import campaign_access, character_lifecycle, onboarding
from src.config import settings
from src.database import async_session_maker
from src.utils import log
from src.views.discord.approvals import approval_view, notify_gms, pending_application_id
from src.views.discord.character_ledgers import ensure_character_ledger
from src.views.discord.permissions import roles


async def notify_foundry_ready(member: discord.Member) -> bool:
    """Send the existing Foundry access message privately."""
    try:
        await member.send(
            f"Your Foundry setup is ready: {settings.FOUNDRY_ACCESS_URL}\n\n"
            "A campaign consent form is being prepared. We will share it when it is ready."
        )
    except discord.HTTPException:
        return False
    return True


class RegistrationCog(commands.GroupCog, group_name="register", group_description="Campaign registration"):
    """Player applications and GM review."""

    @app_commands.command(name="player", description="Apply to join the campaign.")
    async def player(self, interaction: discord.Interaction, player_name: app_commands.Range[str, 1, 80]) -> None:
        """Open or reuse the current application workflow."""
        name = player_name.strip()
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID or not name:
            await interaction.response.send_message("Apply from the campaign server with a display name.")
            return
        is_gm = campaign_access.can_review(interaction.guild_id, roles(interaction.user))
        if is_gm:
            await interaction.response.defer()
        async with async_session_maker() as session:
            if is_gm:
                message = await onboarding.apply(session, interaction.user.id, name, auto_approve=True)
            else:
                message = await onboarding.apply(session, interaction.user.id, name)
        if is_gm:
            if message == "Application approved.":
                interaction.client.dispatch("campaign_work_added")
                if isinstance(interaction.user, discord.Member):
                    message += " " + await self.setup_member(interaction, interaction.user, character=False)
            await interaction.followup.send(message)
        else:
            request_id = (
                await pending_application_id(interaction.user.id)
                if message == "Application submitted for GM review."
                else None
            )
            if request_id is not None:
                await interaction.response.send_message(
                    message, view=approval_view("player", interaction.user.id, request_id)
                )
                request_message = await interaction.original_response()
                if not await notify_gms(
                    interaction, request_message, "player", request_id, "Player application awaiting approval"
                ):
                    await interaction.followup.send(
                        "The GM approval notification could not be posted. A GM can approve using the button above."
                    )
            else:
                await interaction.response.send_message(message)

    @app_commands.command(name="character", description="Register a character and create its named actor in Foundry.")
    async def character(self, interaction: discord.Interaction, name: app_commands.Range[str, 1, 80]) -> None:
        """Register the caller's character and link its Foundry actor."""
        name = name.strip()
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID or not name:
            await interaction.response.send_message("Apply from the campaign server with a name.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                character = await onboarding.register_character(session, interaction.user.id, name)
        except onboarding.CharacterSetupError as exc:
            message = str(exc)
        except Exception as exc:
            log.warning("Character setup failed for Discord member {} ({})", interaction.user.id, type(exc).__name__)
            message = "Character setup could not finish. Rerun /register character to retry."
        else:
            interaction.client.dispatch("campaign_work_added")
            name = discord.utils.escape_markdown(character.name)
            message = f"{name} is registered. Open Foundry to edit your sheet. {settings.FOUNDRY_ACCESS_URL}"
            if isinstance(interaction.user, discord.Member):
                message += await self.setup_ledger(interaction.user)
        await interaction.followup.send(message, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="retire", description="Retire a member's active character or mark it deceased.")
    async def retire(self, interaction: discord.Interaction, member: discord.Member, deceased: bool = False) -> None:
        """Close a character without removing its history."""
        await interaction.response.defer()
        async with async_session_maker() as session:
            message, move_queued = await character_lifecycle.retire(
                session, member.id, interaction.guild_id, roles(interaction.user), deceased=deceased
            )
        if move_queued:
            interaction.client.dispatch("campaign_work_added")
        await interaction.followup.send(message)

    async def revive_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest closed characters for the selected player."""
        member_id = getattr(interaction.namespace.member, "id", None)
        if member_id is None or not campaign_access.can_review(interaction.guild_id, roles(interaction.user)):
            return []
        async with async_session_maker() as session:
            characters = await character_lifecycle.revivable_characters(session, member_id, current.strip())
        return [
            app_commands.Choice(
                name=f"{entry.name[:70]} · {entry.status} · {entry.id.hex[:8]}",
                value=str(entry.id),
            )
            for entry in characters
        ]

    @app_commands.command(name="revive", description="Restore a retired or deceased character to active play.")
    @app_commands.describe(member="Character owner", character="Select a retired or deceased character by name")
    @app_commands.autocomplete(character=revive_choices)
    async def revive(self, interaction: discord.Interaction, member: discord.Member, character: str) -> None:
        """Restore an existing character after a GM decision."""
        try:
            character_id = UUID(character)
        except ValueError:
            await interaction.response.send_message("Select a character from the suggestions.")
            return
        await interaction.response.defer()
        async with async_session_maker() as session:
            message, move_queued = await character_lifecycle.revive(
                session, member.id, character_id, interaction.guild_id, roles(interaction.user)
            )
        if move_queued:
            interaction.client.dispatch("campaign_work_added")
        await interaction.followup.send(message)

    @app_commands.command(name="pending", description="List player applications awaiting GM review.")
    async def pending(self, interaction: discord.Interaction) -> None:
        """Show the oldest applications to campaign GMs."""
        if not campaign_access.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.")
            return
        async with async_session_maker() as session:
            records = await onboarding.pending_applications(session)
        message = "\n".join(
            f"{discord.utils.escape_markdown(record.name)} · <@{record.discord_id}>" for record in records
        )
        await interaction.response.send_message(
            message or "No pending applications.", allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(name="approve", description="Approve a player application.")
    async def approve(self, interaction: discord.Interaction, member: discord.Member) -> None:
        """Commit approval before contacting Foundry."""
        await interaction.response.defer()
        async with async_session_maker() as session:
            message = await onboarding.review(
                session,
                member.id,
                interaction.user.id,
                interaction.guild_id,
                roles(interaction.user),
                is_gm=campaign_access.can_review(interaction.guild_id, roles(member)),
            )
        if message == "Application approved.":
            interaction.client.dispatch("campaign_work_added")
            message += " " + await self.setup_member(interaction, member, character=False)
        await interaction.followup.send(message)

    @app_commands.command(name="reject", description="Reject a player application privately.")
    async def reject(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app_commands.Range[str, 1, 500],
    ) -> None:
        """Record a rejection and send the applicant its reason."""
        if not reason.strip():
            await interaction.response.send_message("Enter a reason.")
            return
        async with async_session_maker() as session:
            message = await onboarding.review(
                session,
                member.id,
                interaction.user.id,
                interaction.guild_id,
                roles(interaction.user),
                is_gm=False,
                reason=reason.strip(),
            )
        if message == "Application rejected.":
            try:
                await member.send(f"Your campaign application was rejected. Reason: {reason}")
            except discord.HTTPException:
                message += " The applicant could not receive a DM."
        await interaction.response.send_message(message)

    @app_commands.command(name="retry", description="Retry an approved member's Foundry setup.")
    async def retry(self, interaction: discord.Interaction, member: discord.Member, character: bool = False) -> None:
        """Reconcile the same documents and resend the Foundry link if requested."""
        await interaction.response.defer()
        await interaction.followup.send(
            await self.setup_member(interaction, member, character=character, resend_link=True)
        )

    async def setup_member(
        self, interaction: discord.Interaction, member: discord.Member, *, character: bool, resend_link: bool = False
    ) -> str:
        """Report provisioning and notification separately from approval."""
        if not campaign_access.can_review(interaction.guild_id, roles(interaction.user)):
            return "GM access required."
        ledger_message = await self.setup_ledger(member) if character else ""
        try:
            async with async_session_maker() as session:
                message = await onboarding.provision(
                    session, member.id, interaction.guild_id, roles(interaction.user), character=character
                )
        except Exception as exc:
            log.warning("Foundry setup failed for Discord member {} ({})", member.id, type(exc).__name__)
            return "Foundry setup is pending. Use /register retry." + ledger_message
        if (message == onboarding.PROVISIONED or (resend_link and message == onboarding.ALREADY_PROVISIONED)) and (
            not await notify_foundry_ready(member)
        ):
            message += " The player could not receive a DM."
        return message + ledger_message

    async def setup_ledger(self, member: discord.Member) -> str:
        """Create or recover the active character's ledger post."""
        try:
            thread = await ensure_character_ledger(member)
            if thread is not None:
                return f" Ledger: {thread.jump_url}"
            if settings.DISCORD_LEDGER_FORUM_ID is None:
                return " Ledger forum is unconfigured."
        except (discord.HTTPException, ValueError) as exc:
            log.warning("Ledger setup failed for Discord member {} ({})", member.id, type(exc).__name__)
            return " Ledger setup is pending. Kevin will retry it automatically."
        return ""


async def setup(bot: commands.Bot) -> None:
    """Install the campaign registration commands."""
    await bot.add_cog(RegistrationCog())
