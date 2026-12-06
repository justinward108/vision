"""Private, user-bound FAQ page controls; no API calls."""
import math

import discord


def faq_page(questions, page):
    pages = max(1, math.ceil(len(questions) / 12))
    listing = "\n".join(f"• {q}" for q in questions[(page - 1) * 12:page * 12])
    return (
        f"**Saved common answers · page {page}/{pages}**\n"
        + (listing or "No saved FAQ is currently within its review period.")
        + "\n\nUse Previous / Next to browse, then `/faq question:` or `/ask` for an answer. "
        "Saved answers use no paid AI allowance. Buttons expire after 15 minutes; rerun `/faq` to reopen."
    )


class FAQPages(discord.ui.View):
    def __init__(self, user_id, questions, page=1):
        super().__init__(timeout=900)
        self.user_id = user_id
        self.questions = tuple(questions)
        self.page = page
        self.pages = max(1, math.ceil(len(questions) / 12))
        self.previous.disabled = page <= 1
        self.next.disabled = page >= self.pages

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/faq` to open your own private list.", ephemeral=True)
            return False
        return True

    async def show(self, interaction, page):
        page = max(1, min(self.pages, page))
        # A fresh view gives each button a fixed destination, so duplicate clicks
        # cannot accidentally advance more than one page.
        await interaction.response.edit_message(
            content=faq_page(self.questions, page),
            view=FAQPages(self.user_id, self.questions, page),
        )
        self.stop()

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.show(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        await self.show(interaction, self.page + 1)
