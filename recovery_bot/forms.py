"""Interactive worksheets filled out one question at a time in Discord.

Answers live only in the in-memory view for that one private worksheet message.
They are never written to disk, logged, or sent to OpenAI. When the worksheet is
stopped, finished or its controls expire, the bot drops them; the private
Discord message keeps showing whatever the participant wrote until they dismiss it.
"Send me a copy" sends the answers to the participant's DMs; if DMs are closed,
it says so and the answers stay in the private message.
"""
import logging

import discord

from .catalog import WORKSHEETS_BY_ID
from .exercises import KEEP_NOTE
from .policy import EMERGENCY_MESSAGE, possible_emergency

ANSWER_LIMIT = 1000
CONTROL_TIMEOUT = 3600  # Seconds of inactivity before the buttons stop working.
CONTENT_LIMIT = 2000
EMBED_BUDGET = 5500  # Discord allows 6000 characters across a message's embeds.


def _quote(text: str, limit: int | None = None) -> str:
    text = text.strip()
    if limit is not None and len(text) > limit:
        text = text[: max(1, limit - 1)].rstrip() + "…"
    return "\n".join("> " + line if line.strip() else ">" for line in text.splitlines()) or ">"


def _sheet_name(form: dict) -> str:
    sheet = WORKSHEETS_BY_ID.get(form["worksheet_id"])
    return sheet["name"] if sheet else form["worksheet_id"]


def _question_label(form: dict, step: int) -> str:
    return f"Question {step + 1}: {form['questions'][step]['prompt']}"


def form_text(form: dict, step: int, answers: dict | None = None) -> str:
    answers = answers or {}
    name = _sheet_name(form)
    questions = form["questions"]
    heading = f"**{form['worksheet_id']} · {name}**"
    if step < 0:
        return (
            f"{heading}\n{form['intro']}\n\n"
            "This worksheet asks one question at a time. Use **Answer** to type your "
            "response to each question; Vision shows it back to you here so you can keep track. "
            "You can skip, go back, pause or stop at any point.\n\n"
            f"{KEEP_NOTE}\n\nSelect **Begin** when you're ready."
        )
    if step >= len(questions):
        count = sum(1 for key in answers if answers[key].strip())
        summary = (
            f"You answered {count} of {len(questions)} questions. Everything you wrote is shown below."
            if answers else "You did not type any answers."
        )
        return (
            f"{heading}\n**You have reached the end.**\n{summary}\n\n"
            "Use **Send me a copy** to have your answers sent to your DMs, or **My answers** to review them here.\n\n"
            f"{KEEP_NOTE}"
        )
    current = questions[step]
    text = f"{heading}\n**Question {step + 1} of {len(questions)}**\n\n{current['prompt']}\n\n"
    answer = answers.get(step)
    if answer:
        text += "**Your answer**\n"
        room = CONTENT_LIMIT - len(text) - 80
        text += _quote(answer, room) + "\n\nUse **Edit answer** to change it, or **Next** to continue."
    else:
        text += "Use **Answer** to type a response, or **Skip** to move on."
    return text


def form_recap_embeds(form: dict, answers: dict, exclude: int | None = None) -> list[discord.Embed]:
    """Earlier answers as an embed. Shortened to fit Discord limits."""
    keys = sorted(key for key in answers if key != exclude and answers[key].strip())
    if not keys:
        return []
    embed = discord.Embed(title="Your answers so far")
    per_field = min(1000, max(120, (EMBED_BUDGET - 200) // len(keys) - 110))
    shortened = False
    for key in keys:
        name = _question_label(form, key)
        if len(name) > 250:
            name = name[:249] + "…"
        value = answers[key].strip()
        if len(value) > per_field:
            shortened = True
        embed.add_field(name=name, value=_quote(value, per_field), inline=False)
    if shortened:
        embed.set_footer(text="Long answers are shortened here. Use My answers to see them in full.")
    return [embed]


def form_recap_chunks(form: dict, answers: dict) -> list[str]:
    """Every answer in full, split into messages that fit Discord's 2000-character limit."""
    keys = sorted(key for key in answers if answers[key].strip())
    if not keys:
        return ["You have not typed any answers in this worksheet yet."]
    name = _sheet_name(form)
    blocks = [f"**Your answers · {form['worksheet_id']} · {name}**"]
    for key in keys:
        blocks.append(f"**{_question_label(form, key)}**\n{_quote(answers[key])}")
    chunks, current = [], ""
    for block in blocks:
        while len(block) > 1900:  # A single answer never exceeds ANSWER_LIMIT, but stay safe.
            chunks.append(block[:1900])
            block = "> " + block[1900:]
        if current and len(current) + len(block) + 2 > 1900:
            chunks.append(current)
            current = block
        else:
            current = f"{current}\n\n{block}" if current else block
    if current:
        chunks.append(current)
    return chunks


async def _send_chunks(interaction: discord.Interaction, chunks: list[str]):
    for chunk in chunks:
        await interaction.followup.send(chunk, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


class FormAnswerModal(discord.ui.Modal):
    def __init__(self, view: "WorksheetFormView"):
        step = view.step
        form = view.form
        question = form["questions"][step]
        super().__init__(title=f"Question {step + 1} of {len(form['questions'])}", timeout=CONTROL_TIMEOUT)
        self.form_view = view
        self.add_item(discord.ui.TextDisplay(question["prompt"][:4000]))
        self.answer = discord.ui.TextInput(
            style=(discord.TextStyle.short if question.get("style") == "short"
                   else discord.TextStyle.paragraph),
            required=False,
            max_length=ANSWER_LIMIT,
            default=view.answers.get(step, "") or None,
            placeholder=(question.get("placeholder") or "Type here. Leave blank to clear this answer.")[:100],
        )
        self.add_item(discord.ui.Label(
            text="Your answer",
            description="Shown back to you in this worksheet. Not saved by Vision.",
            component=self.answer,
        ))

    async def on_submit(self, interaction: discord.Interaction):
        view = self.form_view
        answers = dict(view.answers)
        text = (self.answer.value or "").strip()
        if text:
            answers[view.step] = text
        else:
            answers.pop(view.step, None)
        await view.render(interaction, view.step, answers)
        if text and possible_emergency(text):
            await interaction.followup.send(EMERGENCY_MESSAGE, ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        # Never log the answer text.
        logging.getLogger("recovery_bot").error("Worksheet answer could not be displayed")
        if not interaction.response.is_done():
            await interaction.response.send_message("That answer could not be shown. Please try again.", ephemeral=True)


class WorksheetFormView(discord.ui.View):
    def __init__(self, owner_id: int, form: dict, step: int = -1, answers: dict | None = None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.owner_id = owner_id
        self.form = form
        self.step = step
        self.answers = dict(answers or {})
        total = len(form["questions"])
        if step < 0:
            self.advance.label = "Begin"
        else:
            self.advance.label = "Next" if self.answers.get(step) else "Skip"
        self.answer.label = "Edit answer" if self.answers.get(step) else "Answer"
        self.back.disabled = step < 0
        self.advance.disabled = step >= total
        self.answer.disabled = step >= total
        self.send_copy.disabled = step < total

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("This worksheet belongs to another user.", ephemeral=True)
        return False

    def message_parts(self, step: int, answers: dict) -> dict:
        total = len(self.form["questions"])
        if step >= total or step < 0:
            embeds = []
        else:
            embeds = form_recap_embeds(self.form, answers, exclude=step)
        return {"content": form_text(self.form, step, answers), "embeds": embeds}

    async def render(self, interaction: discord.Interaction, step: int, answers: dict):
        # New immutable step views make repeated clicks show the same next step,
        # rather than incrementing shared state and skipping questions.
        await interaction.response.edit_message(
            **self.message_parts(step, answers),
            view=WorksheetFormView(self.owner_id, self.form, step, answers),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()
        if step >= len(self.form["questions"]) and answers:
            await _send_chunks(interaction, form_recap_chunks(self.form, answers))

    async def move(self, interaction: discord.Interaction, step: int):
        await self.render(interaction, step, self.answers)

    @discord.ui.button(label="Answer", style=discord.ButtonStyle.success, row=0)
    async def answer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(FormAnswerModal(self))

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary, row=0)
    async def advance(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step + 1)

    @discord.ui.button(label="Back", style=discord.ButtonStyle.secondary, row=0)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step - 1)

    @discord.ui.button(label="My answers", style=discord.ButtonStyle.secondary, row=1)
    async def show_answers(self, interaction: discord.Interaction, button: discord.ui.Button):
        chunks = form_recap_chunks(self.form, self.answers)
        await interaction.response.send_message(chunks[0], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        await _send_chunks(interaction, chunks[1:])

    @discord.ui.button(label="Pause", style=discord.ButtonStyle.secondary, row=1)
    async def pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        total = len(self.form["questions"])
        where = f"question {self.step + 1} of {total}" if 0 <= self.step < total else "the start"
        await interaction.response.edit_message(
            content=f"**Paused at {where}.** Resume when you choose, or stop. Controls expire after 60 minutes of inactivity.\n\n{KEEP_NOTE}",
            embeds=form_recap_embeds(self.form, self.answers),
            view=FormResumeView(self.owner_id, self.form, self.step, self.answers),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger, row=1)
    async def stop_form(self, interaction: discord.Interaction, button: discord.ui.Button):
        await stop_form(interaction, self.form, self.answers)
        self.stop()

    @discord.ui.button(label="Send me a copy", style=discord.ButtonStyle.primary, row=2)
    async def send_copy(self, interaction: discord.Interaction, button: discord.ui.Button):
        chunks = form_recap_chunks(self.form, self.answers)
        try:
            for chunk in chunks:
                await interaction.user.send(chunk, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            await interaction.response.send_message(
                "I couldn't send you a DM. Check your privacy settings for this server, then try again. "
                "Your answers are still in this message.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message("Sent — check your DMs.", ephemeral=True)


async def stop_form(interaction: discord.Interaction, form: dict, answers: dict):
    if not answers:
        await interaction.response.edit_message(content="Worksheet stopped.", embeds=[], view=None)
        return
    chunks = form_recap_chunks(form, answers)
    content = f"**Worksheet stopped.** {KEEP_NOTE}"
    if len(content) + 2 + len(chunks[0]) <= CONTENT_LIMIT - 10:
        content += "\n\n" + chunks.pop(0)
    else:
        content += " Your answers are below."
    await interaction.response.edit_message(
        content=content, embeds=[], view=None, allowed_mentions=discord.AllowedMentions.none(),
    )
    await _send_chunks(interaction, chunks)


class FormResumeView(discord.ui.View):
    def __init__(self, owner_id: int, form: dict, step: int, answers: dict | None = None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.owner_id = owner_id
        self.form = form
        self.step = step
        self.answers = dict(answers or {})

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await WorksheetFormView.interaction_check(self, interaction)

    @discord.ui.button(label="Resume", style=discord.ButtonStyle.primary)
    async def resume(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = WorksheetFormView(self.owner_id, self.form, self.step, self.answers)
        await interaction.response.edit_message(
            **view.message_parts(self.step, self.answers), view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger)
    async def stop_form(self, interaction: discord.Interaction, button: discord.ui.Button):
        await stop_form(interaction, self.form, self.answers)
        self.stop()
