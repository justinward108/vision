"""Deterministic prompts. No participant answers are requested or retained."""
import discord

from .catalog import BY_ID, EXERCISES


def exercise_text(tool_id: str, step: int) -> str:
    tool = BY_ID[tool_id]
    prompts = EXERCISES[tool_id]
    heading = f"**{tool_id} · {tool['name']}**"
    if step < 0:
        return (
            f"{heading}\n{tool['description']}\n\n{tool['caution']}\n\n"
            "This independently written walkthrough explains one step at a time. "
            "Write your own answers in your private notes. The Clarify button explains "
            "the current step in more detail. You can skip, pause or stop. "
            "The linked resource provides the original instructions.\n\n"
            f"[Original resource]({tool['source_url']})\nSelect Begin if you want to proceed."
        )
    if step >= len(prompts):
        return f"{heading}\nYou have reached the end. Your notes are yours to keep or discard."
    current = prompts[step]
    return (
        f"{heading}\n**Step {step + 1} of {len(prompts)}**\n\n"
        f"{current['explanation']}\n\n**{current['question']}**\n\n"
        "Keep your answer in your own notes. Continue when ready, or skip this question."
    )


def clarification_text(tool_id: str, step: int) -> str:
    tool = BY_ID[tool_id]
    prompts = EXERCISES[tool_id]
    if step < 0:
        detail = "Begin opens the first step. Each step explains its purpose and asks a neutral question. Write privately, then continue when you choose."
    elif step >= len(prompts):
        detail = "You have completed the prompts. Back lets you revisit a step. You decide what to retain or revise in your own notes."
    else:
        detail = prompts[step]["clarification"]
    return f"**{tool['name']}**\n\n{detail}\n\n[Original resource]({tool['source_url']})"


class ExerciseView(discord.ui.View):
    def __init__(self, owner_id: int, tool_id: str, step: int = -1):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.tool_id = tool_id
        self.step = step
        self.advance.label = "Begin" if step < 0 else "Next / skip"
        self.back.disabled = step < 0
        self.advance.disabled = step >= len(EXERCISES[tool_id])

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("This exercise belongs to another user.", ephemeral=True)
        return False

    async def move(self, interaction: discord.Interaction, step: int):
        # New immutable step views make repeated clicks show the same next step,
        # rather than incrementing shared state and skipping questions.
        await interaction.response.edit_message(
            content=exercise_text(self.tool_id, step),
            view=ExerciseView(self.owner_id, self.tool_id, step),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @discord.ui.button(label="Next / skip", style=discord.ButtonStyle.primary)
    async def advance(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step + 1)

    @discord.ui.button(label="Back", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.step - 1)

    @discord.ui.button(label="Clarify", style=discord.ButtonStyle.secondary)
    async def clarify(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            clarification_text(self.tool_id, self.step), ephemeral=True,
        )

    @discord.ui.button(label="Pause", style=discord.ButtonStyle.secondary)
    async def pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = ResumeView(self.owner_id, self.tool_id, self.step)
        await interaction.response.edit_message(content="Paused. Resume when you choose, or stop.", view=view)

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Exercise stopped.", view=None)


class ResumeView(discord.ui.View):
    def __init__(self, owner_id: int, tool_id: str, step: int):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.tool_id = tool_id
        self.step = step

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await ExerciseView.interaction_check(self, interaction)

    @discord.ui.button(label="Resume", style=discord.ButtonStyle.primary)
    async def resume(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content=exercise_text(self.tool_id, self.step),
            view=ExerciseView(self.owner_id, self.tool_id, self.step),
        )

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Exercise stopped.", view=None)
