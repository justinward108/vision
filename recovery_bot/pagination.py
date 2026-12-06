"""Private, user-bound FAQ page controls; no API calls."""
import math

import discord
from .faq import saved_answer


def faq_page(questions, page):
    pages = max(1, math.ceil(len(questions) / 12))
    listing = "\n".join(f"• {q}" for q in questions[(page - 1) * 12:page * 12])
    return (
        f"**Saved common answers · page {page}/{pages}**\n"
        + (listing or "No saved FAQ is currently within its review period.")
        + "\n\nChoose a question from the dropdown below to read its answer. Use Previous / Next to browse. "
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
        visible = self.questions[(page - 1) * 12:page * 12]
        if visible:
            self.add_item(FAQQuestionSelect(visible))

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


class FAQQuestionSelect(discord.ui.Select):
    def __init__(self, questions):
        self.questions = tuple(questions)
        super().__init__(
            placeholder="Choose a question to read its answer",
            options=[discord.SelectOption(label=q[:100], value=str(i))
                     for i, q in enumerate(questions)],
            row=1,
        )

    async def callback(self, interaction):
        try:
            index = int(self.values[0])
            if not 0 <= index < len(self.questions):
                raise ValueError("Invalid selection")
            answer = saved_answer(self.questions[index])
        except (ValueError, IndexError):
            answer = None
        await interaction.response.send_message(
            embed=discord.Embed(description=answer or "This saved answer is no longer available. Run `/faq` to refresh the list."),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
