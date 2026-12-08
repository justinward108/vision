"""Guided exercises with typed answers shown back to the participant.

Answers live only in the in-memory view for that one private exercise message.
They are never written to disk, logged, or sent to OpenAI. When the exercise is
stopped, finished or its controls expire, the bot drops them; the private
Discord message keeps showing whatever the participant wrote until they dismiss it.
"""
import logging

import discord

from .catalog import BY_ID, EXERCISES
from .policy import EMERGENCY_MESSAGE, possible_emergency

FOCUS = -1  # Answer slot for "what are you working on?" on the intro screen.
ANSWER_LIMIT = 1000
CLARIFY_LIMIT = 500
CONTROL_TIMEOUT = 3600  # Seconds of inactivity before the buttons stop working.
CONTENT_LIMIT = 2000
EMBED_BUDGET = 5500  # Discord allows 6000 characters across a message's embeds.

KEEP_NOTE = (
    "Vision does not save your answers. They stay visible in this private message "
    "until you dismiss it, and Discord can clear private messages when the app reloads. "
    "Copy anything you want to keep."
)


def _quote(text: str, limit: int | None = None) -> str:
    text = text.strip()
    if limit is not None and len(text) > limit:
        text = text[: max(1, limit - 1)].rstrip() + "…"
    return "\n".join("> " + line if line.strip() else ">" for line in text.splitlines()) or ">"


def _step_label(tool_id: str, step: int) -> str:
    if step == FOCUS:
        return "What you're working on"
    return f"Step {step + 1}: {EXERCISES[tool_id][step]['question']}"


def exercise_text(tool_id: str, step: int, answers: dict | None = None) -> str:
    answers = answers or {}
    tool = BY_ID[tool_id]
    prompts = EXERCISES[tool_id]
    heading = f"**{tool_id} · {tool['name']}**"
    focus = answers.get(FOCUS)
    focus_line = f"**Working on**\n{_quote(focus, 300)}\n\n" if focus and step >= 0 else ""
    if step < 0:
        text = (
            f"{heading}\n{tool['description']}\n\n{tool['caution']}\n\n"
            "This walkthrough explains one step at a time. Use **Answer** to type your "
            "response to each step; Vision shows it back to you here so you can keep track. "
            "**Clarify** explains the current step, and you can type a question about it. "
            "You can skip, go back, pause or stop at any point.\n\n"
            f"{KEEP_NOTE}\n\n"
            "Optional: use **Answer** now to note what you want to work on. "
            f"It will stay at the top of each step.\n\n[Original resource]({tool['source_url']})\n"
            "Select **Begin** when you're ready."
        )
        if focus:
            text += f"\n\n**Working on**\n{_quote(focus, 400)}"
        return text
    if step >= len(prompts):
        count = sum(1 for key in answers if key != FOCUS)
        summary = (
            f"You answered {count} of {len(prompts)} steps. Everything you wrote is shown below."
            if answers else "You did not type any answers."
        )
        return f"{heading}\n{focus_line}**You have reached the end.**\n{summary}\n\n{KEEP_NOTE}"
    current = prompts[step]
    text = (
        f"{heading}\n{focus_line}**Step {step + 1} of {len(prompts)}**\n\n"
        f"{current['explanation']}\n\n**{current['question']}**\n\n"
    )
    answer = answers.get(step)
    if answer:
        text += "**Your answer**\n"
        room = CONTENT_LIMIT - len(text) - 80
        text += _quote(answer, room) + "\n\nUse **Edit answer** to change it, or **Next** to continue."
    else:
        text += "Use **Answer** to type a response, or **Skip** to move on."
    return text


def recap_embeds(tool_id: str, answers: dict, exclude: int | None = None, full: bool = False) -> list[discord.Embed]:
    """Earlier answers as an embed. Shortened to fit Discord limits unless full=True
    (full recaps are split across several messages by full_recap_chunks)."""
    keys = sorted(key for key in answers if key != exclude and key != FOCUS and answers[key].strip())
    if not keys:
        return []
    embed = discord.Embed(title="Your answers so far")
    per_field = min(1000, max(120, (EMBED_BUDGET - 200) // len(keys) - 110))
    shortened = False
    for key in keys:
        name = _step_label(tool_id, key)
        if len(name) > 250:
            name = name[:249] + "…"
        value = answers[key].strip()
        if len(value) > per_field:
            shortened = True
        embed.add_field(name=name, value=_quote(value, per_field), inline=False)
    if shortened:
        embed.set_footer(text="Long answers are shortened here. Use My answers to see them in full.")
    return [embed]


def full_recap_chunks(tool_id: str, answers: dict) -> list[str]:
    """Every answer in full, split into messages that fit Discord's 2000-character limit."""
    keys = sorted(key for key in answers if answers[key].strip())
    if not keys:
        return ["You have not typed any answers in this exercise yet."]
    tool = BY_ID[tool_id]
    blocks = [f"**Your answers · {tool_id} · {tool['name']}**"]
    for key in keys:
        blocks.append(f"**{_step_label(tool_id, key)}**\n{_quote(answers[key])}")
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


def clarification_text(tool_id: str, step: int) -> str:
    tool = BY_ID[tool_id]
    prompts = EXERCISES[tool_id]
    if step < 0:
        detail = ("Begin opens the first step. Each step explains its purpose and asks a neutral question. "
                  "Answer lets you type a response, which is shown back to you. You can also skip any step.")
    elif step >= len(prompts):
        detail = "You have completed the prompts. Back lets you revisit and edit a step. My answers shows everything you typed."
    else:
        detail = prompts[step]["clarification"]
    return f"**{tool['name']}**\n\n{detail}\n\n[Original resource]({tool['source_url']})"


def clarify_request(tool_id: str, step: int, question: str) -> str:
    """The text sent to the sourced-answer service. It never includes exercise answers."""
    tool = BY_ID[tool_id]
    prompts = EXERCISES[tool_id]
    if 0 <= step < len(prompts):
        location = (f"They are on step {step + 1} of {len(prompts)}. Step explanation: {prompts[step]['explanation']} "
                    f"Step question: {prompts[step]['question']}")
    else:
        location = "They are on the introduction or end screen of the walkthrough."
    return (
        f"A user doing a self-guided walkthrough of the coping tool {tool['name']} ({tool_id}; original resource "
        f"{tool['source_url']}) asks for clarification. {location} Their question about the step: {question} "
        "Explain what the step or field means and how the tool is generally used, in neutral language, with sources. "
        "Do not write, suggest or evaluate their personal answer, and do not give example answers."
    )


async def _send_chunks(interaction: discord.Interaction, chunks: list[str]):
    for chunk in chunks:
        await interaction.followup.send(chunk, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


class AnswerModal(discord.ui.Modal):
    def __init__(self, view: "ExerciseView"):
        step = view.step
        tool_id = view.tool_id
        if step == FOCUS:
            title = "What are you working on?"
            prompt = ("Optional. Describe the situation, problem or goal you want to use this exercise for. "
                      "It stays at the top of each step.")
        else:
            prompts = EXERCISES[tool_id]
            title = f"Step {step + 1} of {len(prompts)}"
            prompt = f"**{prompts[step]['question']}**\n{prompts[step]['explanation']}"
        super().__init__(title=title[:45], timeout=CONTROL_TIMEOUT)
        self.exercise = view
        self.add_item(discord.ui.TextDisplay(prompt[:4000]))
        self.answer = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=ANSWER_LIMIT,
            default=view.answers.get(step, "") or None,
            placeholder="Type here. Leave blank to clear this answer.",
        )
        self.add_item(discord.ui.Label(
            text="Your answer",
            description="Shown back to you in the exercise. Not saved by Vision.",
            component=self.answer,
        ))

    async def on_submit(self, interaction: discord.Interaction):
        view = self.exercise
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
        logging.getLogger("recovery_bot").error("Exercise answer could not be displayed")
        if not interaction.response.is_done():
            await interaction.response.send_message("That answer could not be shown. Please try again.", ephemeral=True)


class ClarifyModal(discord.ui.Modal):
    def __init__(self, view: "ExerciseView"):
        super().__init__(title="Clarify this step", timeout=CONTROL_TIMEOUT)
        self.exercise = view
        self.add_item(discord.ui.TextDisplay(
            "Leave the box empty to see Vision's saved explanation of this step (no AI). "
            "If you type a question, it is also sent for a sourced answer and counts toward the daily AI limit. "
            "Your exercise answers are not sent."
        ))
        self.question = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, required=False, max_length=CLARIFY_LIMIT,
            placeholder="What would you like explained about this step?",
        )
        self.add_item(discord.ui.Label(text="Your question (optional)", component=self.question))

    async def on_submit(self, interaction: discord.Interaction):
        view = self.exercise
        saved = clarification_text(view.tool_id, view.step)
        question = (self.question.value or "").strip()
        if not question:
            await interaction.response.send_message(saved, ephemeral=True)
            return
        from .app import send_answer  # Local import: app imports this module.
        await send_answer(
            interaction.client, interaction, clarify_request(view.tool_id, view.step, question), "information",
            preface=saved + "\n\nLooking up your question…",
            display_question=question,
        )


class ExerciseView(discord.ui.View):
    def __init__(self, owner_id: int, tool_id: str, step: int = -1, answers: dict | None = None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.owner_id = owner_id
        self.tool_id = tool_id
        self.step = step
        self.answers = dict(answers or {})
        total = len(EXERCISES[tool_id])
        if step < 0:
            self.advance.label = "Begin"
            self.answer.label = "Edit what I'm working on" if self.answers.get(FOCUS) else "Answer"
        else:
            self.advance.label = "Next" if self.answers.get(step) else "Skip"
            self.answer.label = "Edit answer" if self.answers.get(step) else "Answer"
        self.back.disabled = step < 0
        self.advance.disabled = step >= total
        self.answer.disabled = step >= total

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("This exercise belongs to another user.", ephemeral=True)
        return False

    def message_parts(self, step: int, answers: dict) -> dict:
        total = len(EXERCISES[self.tool_id])
        if step >= total:
            embeds = []  # The full recap is sent below the message instead.
        elif step < 0:
            embeds = []
        else:
            embeds = recap_embeds(self.tool_id, answers, exclude=step)
        return {"content": exercise_text(self.tool_id, step, answers), "embeds": embeds}

    async def render(self, interaction: discord.Interaction, step: int, answers: dict):
        # New immutable step views make repeated clicks show the same next step,
        # rather than incrementing shared state and skipping questions.
        await interaction.response.edit_message(
            **self.message_parts(step, answers),
            view=ExerciseView(self.owner_id, self.tool_id, step, answers),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()
        if step >= len(EXERCISES[self.tool_id]) and answers:
            await _send_chunks(interaction, full_recap_chunks(self.tool_id, answers))

    async def move(self, interaction: discord.Interaction, step: int):
        await self.render(interaction, step, self.answers)

    @discord.ui.button(label="Answer", style=discord.ButtonStyle.success, row=0)
    async def answer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AnswerModal(self))

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary, row=0)
    async def advance(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step + 1)

    @discord.ui.button(label="Back", style=discord.ButtonStyle.secondary, row=0)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step - 1)

    @discord.ui.button(label="Clarify", style=discord.ButtonStyle.secondary, row=1)
    async def clarify(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClarifyModal(self))

    @discord.ui.button(label="My answers", style=discord.ButtonStyle.secondary, row=1)
    async def show_answers(self, interaction: discord.Interaction, button: discord.ui.Button):
        chunks = full_recap_chunks(self.tool_id, self.answers)
        await interaction.response.send_message(chunks[0], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        await _send_chunks(interaction, chunks[1:])

    @discord.ui.button(label="Pause", style=discord.ButtonStyle.secondary, row=1)
    async def pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        total = len(EXERCISES[self.tool_id])
        where = f"step {self.step + 1} of {total}" if 0 <= self.step < total else "the start"
        await interaction.response.edit_message(
            content=f"**Paused at {where}.** Resume when you choose, or stop. Controls expire after 60 minutes of inactivity.\n\n{KEEP_NOTE}",
            embeds=recap_embeds(self.tool_id, self.answers),
            view=ResumeView(self.owner_id, self.tool_id, self.step, self.answers),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger, row=1)
    async def stop_exercise(self, interaction: discord.Interaction, button: discord.ui.Button):
        await stop_exercise(interaction, self.tool_id, self.answers)
        self.stop()


async def stop_exercise(interaction: discord.Interaction, tool_id: str, answers: dict):
    if not answers:
        await interaction.response.edit_message(content="Exercise stopped.", embeds=[], view=None)
        return
    chunks = full_recap_chunks(tool_id, answers)
    content = f"**Exercise stopped.** {KEEP_NOTE}"
    if len(content) + 2 + len(chunks[0]) <= CONTENT_LIMIT - 10:
        content += "\n\n" + chunks.pop(0)
    else:
        content += " Your answers are below."
    await interaction.response.edit_message(
        content=content, embeds=[], view=None, allowed_mentions=discord.AllowedMentions.none(),
    )
    await _send_chunks(interaction, chunks)


class ResumeView(discord.ui.View):
    def __init__(self, owner_id: int, tool_id: str, step: int, answers: dict | None = None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.owner_id = owner_id
        self.tool_id = tool_id
        self.step = step
        self.answers = dict(answers or {})

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await ExerciseView.interaction_check(self, interaction)

    @discord.ui.button(label="Resume", style=discord.ButtonStyle.primary)
    async def resume(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = ExerciseView(self.owner_id, self.tool_id, self.step, self.answers)
        await interaction.response.edit_message(
            **view.message_parts(self.step, self.answers), view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger)
    async def stop_exercise(self, interaction: discord.Interaction, button: discord.ui.Button):
        await stop_exercise(interaction, self.tool_id, self.answers)
        self.stop()
