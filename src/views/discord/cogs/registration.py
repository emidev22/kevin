"""Private player applications and GM review commands."""

import discord
from discord import app_commands
from discord.ext import commands
from sqlmodel import select

from src.application import onboarding
from src.config import settings
from src.database import async_session_maker
from src.models.registration import Registration
from src.utils import log
from src.views.discord.character_ledgers import ensure_character_ledger


def roles(member: discord.Member | discord.User) -> set[int]:
    """Return the member's configured Discord role identifiers."""
    return {role.id for role in member.roles} if isinstance(member, discord.Member) else set()


class RegistrationCog(commands.GroupCog, group_name="register", group_description="Campaign registration"):
    """Player applications and private GM review."""

    @app_commands.command(name="player", description="Apply to join the campaign.")
    async def player(self, interaction: discord.Interaction, player_name: app_commands.Range[str, 1, 80]) -> None:
        """Open or reuse the current application workflow."""
        name = player_name.strip()
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID or not name:
            await interaction.response.send_message(
                "Apply from the campaign server with a display name.", ephemeral=True
            )
            return
        async with async_session_maker() as session:
            message = await onboarding.apply(session, interaction.user.id, name)
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="character", description="Apply to register a new campaign character.")
    async def character(self, interaction: discord.Interaction, name: app_commands.Range[str, 1, 80]) -> None:
        """Submit a separate character application."""
        name = name.strip()
        if not interaction.guild_id or interaction.guild_id != settings.DISCORD_GUILD_ID or not name:
            await interaction.response.send_message("Apply from the campaign server with a name.", ephemeral=True)
            return
        async with async_session_maker() as session:
            message = await onboarding.apply(session, interaction.user.id, name, character=True)
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="retire", description="Retire a member's active character or mark it deceased.")
    async def retire(self, interaction: discord.Interaction, member: discord.Member, deceased: bool = False) -> None:
        """Close a character without removing its history."""
        async with async_session_maker() as session:
            message = await onboarding.retire(
                session, member.id, interaction.guild_id, roles(interaction.user), deceased=deceased
            )
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="pending", description="List pending player applications.")
    async def pending(self, interaction: discord.Interaction) -> None:
        """Show the oldest applications to campaign GMs."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            await interaction.response.send_message("GM access required.", ephemeral=True)
            return
        async with async_session_maker() as session:
            records = (
                await session.exec(
                    select(Registration)
                    .where(Registration.state == "pending")
                    .order_by(Registration.created_at)
                    .limit(15)
                )
            ).all()
        message = "\n".join(
            f"{discord.utils.escape_markdown(record.name)} · <@{record.discord_id}> · "
            f"{'character' if record.is_character else 'player'}"
            for record in records
        )
        await interaction.response.send_message(
            message or "No pending applications.", ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(
        name="approve", description="Approve a player or character application and start Foundry setup."
    )
    async def approve(self, interaction: discord.Interaction, member: discord.Member, character: bool = False) -> None:
        """Commit approval before contacting Foundry."""
        await interaction.response.defer(ephemeral=True)
        async with async_session_maker() as session:
            message = await onboarding.review(
                session,
                member.id,
                interaction.user.id,
                interaction.guild_id,
                roles(interaction.user),
                is_gm=onboarding.can_review(interaction.guild_id, roles(member)),
                character=character,
            )
        if message == "Application approved.":
            message += " " + await self.setup_member(interaction, member, character=character)
        await interaction.followup.send(message, ephemeral=True)

    @app_commands.command(name="reject", description="Reject a player or character application privately.")
    async def reject(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app_commands.Range[str, 1, 500],
        character: bool = False,
    ) -> None:
        """Record a rejection and send the applicant its reason."""
        if not reason.strip():
            await interaction.response.send_message("Enter a reason.", ephemeral=True)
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
                character=character,
            )
        if message == "Application rejected.":
            try:
                await member.send(f"Your campaign application was rejected. Reason: {reason}")
            except discord.HTTPException:
                message += " The applicant could not receive a DM."
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="retry", description="Retry an approved member's Foundry setup.")
    async def retry(self, interaction: discord.Interaction, member: discord.Member, character: bool = False) -> None:
        """Reconcile the same documents and resend the Foundry link if requested."""
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(
            await self.setup_member(interaction, member, character=character), ephemeral=True
        )

    async def setup_member(self, interaction: discord.Interaction, member: discord.Member, *, character: bool) -> str:
        """Report provisioning and notification separately from approval."""
        if not onboarding.can_review(interaction.guild_id, roles(interaction.user)):
            return "GM access required."
        ledger_message = ""
        if character:
            try:
                thread = await ensure_character_ledger(member)
                if thread is not None:
                    ledger_message = f" Ledger: {thread.jump_url}"
                elif settings.DISCORD_LEDGER_FORUM_ID is None:
                    ledger_message = " Ledger forum is unconfigured."
            except (discord.HTTPException, ValueError) as exc:
                log.warning("Ledger setup failed for Discord member {} ({})", member.id, type(exc).__name__)
                ledger_message = " Ledger setup is pending. Use /register retry."
        try:
            async with async_session_maker() as session:
                message = await onboarding.provision(
                    session, member.id, interaction.guild_id, roles(interaction.user), character=character
                )
        except Exception as exc:
            log.warning("Foundry setup failed for Discord member {} ({})", member.id, type(exc).__name__)
            return "Foundry setup is pending. Use /register retry." + ledger_message
        if message == "Foundry setup is complete.":
            try:
                await member.send(f"Your Foundry setup is ready: {settings.FOUNDRY_ACCESS_URL}")
            except discord.HTTPException:
                message += " The player could not receive a DM."
        return message + ledger_message


async def setup(bot: commands.Bot) -> None:
    """Install the campaign registration commands."""
    await bot.add_cog(RegistrationCog())
