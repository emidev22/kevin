"""Shared public Discord pagination for text displays."""

from abc import abstractmethod

import discord


def paginate(lines: list[str]) -> list[str]:
    """Keep whole lines together where possible, leaving room for a heading."""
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
    return pages


class Pager(discord.ui.View):
    """Navigate a fixed set of pages with bounded transitions."""

    def __init__(self, pages: list[str]) -> None:
        super().__init__(timeout=180)
        self.pages = pages
        self.index = 0
        self.update_buttons()

    @abstractmethod
    def content(self) -> str:
        """Render the current page."""

    def update_buttons(self) -> None:
        """Show which page transitions are available."""
        self.previous.disabled = self.index == 0
        self.next_page.disabled = self.index == len(self.pages) - 1

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the previous page."""
        self.index = max(0, self.index - 1)
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button[discord.ui.View]) -> None:
        """Show the next page."""
        self.index = min(len(self.pages) - 1, self.index + 1)
        self.update_buttons()
        await interaction.response.edit_message(
            content=self.content(), view=self, allowed_mentions=discord.AllowedMentions.none()
        )
