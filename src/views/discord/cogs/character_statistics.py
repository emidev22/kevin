"""Discord commands for importing Foundry stats and rolling checks."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from src.application import character_statistics as stats
from src.application.ledger import LedgerError
from src.config import settings
from src.database import async_session_maker

if TYPE_CHECKING:
    from src.integrations.foundry.export import CharacterExport


def skill_pages(snapshot: CharacterExport) -> list[str]:
    """Render imported skill details in pages within Discord's message limit."""
    ranks = ("Untrained", "Trained", "Expert", "Master", "Legendary")
    lines = []
    for skill in sorted(snapshot.statistics.skills.values(), key=lambda item: item.label.casefold()):
        rank = ranks[skill.rank] if skill.rank is not None else "Unknown proficiency"
        lines.append(f"**{discord.utils.escape_markdown(skill.label)}** · {rank} · **{skill.modifier:+g}**")
        for modifier in skill.modifiers:
            label = discord.utils.escape_markdown(modifier.label)
            state = "" if modifier.enabled and not modifier.ignored else " (inactive)"
            source = f" · {discord.utils.escape_markdown(modifier.source)}" if modifier.source else ""
            lines.append(f"  {label} {modifier.value:+g} · {modifier.type}{source}{state}")
    pages: list[str] = []
    current = ""
    for line in lines:
        while len(line) > 1700:
            if current:
                pages.append(current)
                current = ""
            pages.append(line[:1700])
            line = line[1700:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > 1700:
            pages.append(current)
            current = line
        else:
            current = candidate
    if current:
        pages.append(current)
    return pages or ["No skills in the imported statistics."]


class SkillPages(discord.ui.View):
    """Let readers navigate a public character skills display."""

    def __init__(self, snapshot: CharacterExport) -> None:
        super().__init__(timeout=180)
        self.pages = skill_pages(snapshot)
        self.name = discord.utils.escape_markdown(snapshot.actor.name[:100])
        self.exported = snapshot.exportedAt.date().isoformat()
        self.index = 0
        self.update_buttons()

    def update_buttons(self) -> None:
        """Show which page transitions are available."""
        self.previous.disabled = self.index == 0
        self.next_page.disabled = self.index == len(self.pages) - 1

    def content(self) -> str:
        """Return the current page with character and export context."""
        return (
            f"**{self.name} · Skills** · Page {self.index + 1}/{len(self.pages)} · Exported {self.exported}\n"
            f"{self.pages[self.index]}"
        )

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the previous page."""
        self.index -= 1
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the next page."""
        self.index += 1
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )


class CharacterStatisticsCog(commands.Cog):
    """Let players use their active character's prepared statistics."""

    character = app_commands.Group(name="character", description="Manage your active character")
    roll = app_commands.Group(name="roll", description="Roll a d20 check")

    @character.command(name="skills", description="Show imported skills, proficiencies, and modifiers.")
    async def skills(self, interaction: discord.Interaction) -> None:
        """Display all imported skills and Lore for the active character."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                snapshot = await stats.get_statistics(session, interaction.user.id)
        except (stats.StatisticsError, LedgerError) as exc:
            await interaction.followup.send(str(exc))
            return
        view = SkillPages(snapshot)
        await interaction.followup.send(view.content(), view=view, allowed_mentions=discord.AllowedMentions.none())

    @character.command(name="import", description="Import a Fluxgate statistics JSON export.")
    async def import_character(self, interaction: discord.Interaction, export: discord.Attachment) -> None:
        """Import stats for the invoking player's active character."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        if export.size > stats.MAX_EXPORT_BYTES:
            await interaction.response.send_message("The Foundry export must be 256 KiB or smaller.")
            return
        await interaction.response.defer()
        try:
            data = await export.read()
            async with async_session_maker() as session:
                snapshot = await stats.import_statistics(session, interaction.user.id, data)
        except discord.HTTPException:
            await interaction.followup.send("Could not read the attachment. Try uploading it again.")
        except (stats.StatisticsError, LedgerError) as exc:
            await interaction.followup.send(str(exc))
        else:
            name = discord.utils.escape_markdown(snapshot.actor.name[:100])
            await interaction.followup.send(
                f"Imported statistics for **{name}**. Use `/roll check` to roll with them.",
                allowed_mentions=discord.AllowedMentions.none(),
            )

    async def check_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Suggest cached skills, Lore, saves, and Perception."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            return []
        try:
            async with async_session_maker() as session:
                snapshot = await stats.get_statistics(session, interaction.user.id)
        except stats.StatisticsError, LedgerError:
            return []
        term = current.casefold().strip()
        return [
            app_commands.Choice(name=check.label[:100], value=key)
            for key, check in stats.available_checks(snapshot).items()
            if len(key) <= 100 and (term in check.label.casefold() or term in key.casefold())
        ][:25]

    @roll.command(name="check", description="Roll a skill, Lore, save, or Perception check.")
    @app_commands.autocomplete(statistic=check_choices)
    @app_commands.describe(adjustment="Net situational bonus or penalty", dc="Optional difficulty class")
    async def check(
        self, interaction: discord.Interaction, statistic: str, adjustment: int = 0, dc: int | None = None
    ) -> None:
        """Use the imported modifier and an optional situational adjustment."""
        if interaction.guild_id is None or interaction.guild_id != settings.DISCORD_GUILD_ID:
            await interaction.response.send_message("Use this command in the campaign server.")
            return
        await interaction.response.defer()
        try:
            async with async_session_maker() as session:
                snapshot = await stats.get_statistics(session, interaction.user.id)
        except (stats.StatisticsError, LedgerError) as exc:
            await interaction.followup.send(str(exc))
            return
        check = stats.available_checks(snapshot).get(statistic)
        if check is None:
            await interaction.followup.send("Choose a statistic from the suggestions.")
            return
        label = discord.utils.escape_markdown(check.label[:100])
        name = discord.utils.escape_markdown(snapshot.actor.name[:100])
        result = roll_text(check.modifier, adjustment, dc)
        await interaction.followup.send(
            f"**{name} · {label}**\n{result}\nFoundry export date: {snapshot.exportedAt.date().isoformat()}",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @roll.command(name="d20", description="Roll a d20 with an optional modifier and DC.")
    async def d20(self, interaction: discord.Interaction, modifier: int = 0, dc: int | None = None) -> None:
        """Roll a standalone check without a character snapshot."""
        await interaction.response.send_message(roll_text(0, modifier, dc))


def roll_text(base: float, adjustment: int, dc: int | None) -> str:
    """Render the die, modifiers, total, and any result against a DC."""
    die, total, degree = stats.roll_d20(base, adjustment, dc)
    text = f"d20: **{die}** · Base: {base:+g} · Adjustment: {adjustment:+d} · Total: **{total:g}**"
    if dc is not None:
        text += f" · DC {dc}: **{degree}**"
    return text


async def setup(bot: commands.Bot) -> None:
    """Install the character import and roll commands."""
    await bot.add_cog(CharacterStatisticsCog())
