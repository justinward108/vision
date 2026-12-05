"""Outbound Discord Gateway client. No HTTP listener or local TCP port."""
import logging
import math
from datetime import datetime, timezone

import aiohttp
import discord
from discord import app_commands

from .answers import AnswerService, AnswerUnavailable, split_answer
from .budget import Budget, BudgetExceeded
from .catalog import find_tools, tool_card
from .config import Settings
from .exercises import ExerciseView, exercise_text
from .faq import FAQS, current_entry, saved_answer
from .policy import EMERGENCY_MESSAGE, possible_emergency


class RecoveryBot(discord.Client):
    def __init__(self, settings: Settings):
        super().__init__(intents=discord.Intents.none(), allowed_mentions=discord.AllowedMentions.none())
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.budget = Budget(
            settings.state_path, settings.discord_token, settings.daily_limit, settings.user_daily_limit,
            settings.off_topic_threshold, settings.off_topic_window_minutes, settings.off_topic_cooldown_minutes,
        )
        self.http_session = None
        self.answers = None
        register_commands(self)

    async def setup_hook(self):
        self.http_session = aiohttp.ClientSession()
        self.answers = AnswerService(self.settings, self.budget, self.http_session)
        if self.settings.guild_id:
            guild = discord.Object(id=self.settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

    async def close(self):
        if self.http_session:
            await self.http_session.close()
        await super().close()


async def send_answer(bot: RecoveryBot, interaction: discord.Interaction, question: str, kind: str):
    if possible_emergency(question):
        await interaction.response.send_message(EMERGENCY_MESSAGE, ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        answer = await bot.answers.answer(interaction.user.id, question, kind)
        chunks = split_answer(answer)
    except (AnswerUnavailable, BudgetExceeded) as error:
        await interaction.followup.send(str(error), ephemeral=True)
        return
    except Exception:
        # Never log Discord payloads, questions, worksheet content or API bodies.
        logging.getLogger("recovery_bot").error("Information request failed unexpectedly")
        await interaction.followup.send("The lookup failed. Please try again later.", ephemeral=True)
        return
    # One embed per message keeps UTF-16 sizes below Discord's limits, including emoji.
    for chunk in chunks:
        await interaction.followup.send(
            embed=discord.Embed(description=chunk),
            ephemeral=True, allowed_mentions=discord.AllowedMentions.none(),
        )


def register_commands(bot: RecoveryBot):
    async def autocomplete(interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=f"{t['id']} · {t['name']}"[:100], value=t["id"]) for t in find_tools(current)[:25]]

    @bot.tree.command(name="vision-help", description="Commands, privacy and information boundaries")
    async def help_command(interaction: discord.Interaction):
        await interaction.response.send_message(
            "**Vision**\n`/tools` browses 64 tools. `/tool` explains one. "
            "`/faq` lists saved answers that use no paid AI lookup. "
            "`/exercise` offers neutral, optional steps. `/worksheet` finds a form. "
            "`/ask` explains recovery programs (12-step, secular and faith-based), "
            "treatments and mental-health information. `/medication` "
            "looks up uses, common off-label uses and side effects. `/resources` "
            "looks for non-police crisis and peer services.\n\n"
            "Replies are visible only to you in Discord. Saved answers stay local. Other `/ask` questions, "
            "`/medication`, `/worksheet` and `/resources` go to OpenAI and may lead "
            "to web searches. Omit identifying details. The bot stores usage counts, "
            "not question text or exercise answers. Discord and OpenAI have their "
            "own data policies. Exercises use your own private notes.\n\n"
            "This is general information. It cannot monitor safety or dispatch help. "
            "In immediate medical danger, seek urgent medical care.\n\n"
            f"AI limits are {bot.settings.daily_limit} questions per UTC day for this bot "
            f"and {bot.settings.user_daily_limit} per person. "
            f"{bot.settings.off_topic_threshold} off-topic questions within {bot.settings.off_topic_window_minutes} minutes "
            f"pause AI questions for {bot.settings.off_topic_cooldown_minutes} minutes. "
            "Tools and exercises do not use AI.",
            ephemeral=True,
        )

    @bot.tree.command(name="faq", description="Browse source-checked common answers without using paid AI")
    async def faq_command(interaction: discord.Interaction, question: str = ""):
        if question:
            answer = saved_answer(question)
            await interaction.response.send_message(
                answer or "No current saved answer matches that question. Use `/faq` to browse or `/ask` for a researched answer.",
                ephemeral=True,
            )
            return
        today = datetime.now(timezone.utc).date()
        questions = [entry["question"] for entry in FAQS if current_entry(entry, today)]
        listing = "\n".join(f"• {question}" for question in questions)
        await interaction.response.send_message(
            "**Saved common answers**\n" + (listing or "No saved FAQ is currently within its review period.")
            + "\n\nUse `/faq question:` or ask one of these through `/ask`. Saved answers and tool definitions use no OpenAI calls or daily AI allowance.",
            ephemeral=True,
        )

    @bot.tree.command(name="tools", description="Browse or search the 64 tools by name")
    async def tools_command(interaction: discord.Interaction, search: str = "", page: int = 1):
        tools = find_tools(search)
        pages = max(1, math.ceil(len(tools) / 12))
        if not 1 <= page <= pages:
            await interaction.response.send_message(f"Choose a page from 1 to {pages}.", ephemeral=True)
            return
        rows = [f"**{t['id']}** {t['name']}" for t in tools[(page - 1) * 12:page * 12]]
        await interaction.response.send_message(
            f"**Tools · page {page}/{pages}**\n" + ("\n".join(rows) or "No matching tool name. Try an ID such as T21."),
            ephemeral=True,
        )

    @bot.tree.command(name="tool", description="Explain a user-chosen tool and show its original source")
    @app_commands.autocomplete(tool=autocomplete)
    async def tool_command(interaction: discord.Interaction, tool: str):
        matches = find_tools(tool)
        if len(matches) != 1:
            await interaction.response.send_message("Choose a tool ID from `/tools`.", ephemeral=True)
            return
        await interaction.response.send_message(tool_card(matches[0]), ephemeral=True)

    @bot.tree.command(name="exercise", description="Walk through a chosen tool with your own private notes")
    @app_commands.autocomplete(tool=autocomplete)
    async def exercise_command(interaction: discord.Interaction, tool: str):
        matches = find_tools(tool)
        if len(matches) != 1:
            await interaction.response.send_message("Choose a tool ID from `/tools`.", ephemeral=True)
            return
        tool_id = matches[0]["id"]
        await interaction.response.send_message(
            exercise_text(tool_id, -1), view=ExerciseView(interaction.user.id, tool_id), ephemeral=True,
        )

    @bot.tree.command(name="ask", description="Get cited recovery or mental-health information")
    async def ask_command(interaction: discord.Interaction, question: str):
        await send_answer(bot, interaction, question, "information")

    @bot.tree.command(name="medication", description="Look up approved and common off-label uses, side effects and warnings")
    async def medication_command(interaction: discord.Interaction, name: str, country: str, question: str = "Uses, side effects and warnings"):
        await send_answer(bot, interaction, f"Medication: {name}. Country: {country}. Question: {question}", "medication")

    @bot.tree.command(name="worksheet", description="Find the original resource or worksheet for a chosen tool")
    @app_commands.autocomplete(tool=autocomplete)
    async def worksheet_command(interaction: discord.Interaction, tool: str):
        matches = find_tools(tool)
        if len(matches) != 1:
            await interaction.response.send_message("Choose a tool ID from `/tools`.", ephemeral=True)
            return
        chosen = matches[0]
        await send_answer(bot, interaction, f"Find the original worksheet or resource for {chosen['name']}. Start with {chosen['source_url']}. Verify whether it is a direct download, a web page, or requires payment/registration.", "worksheet")

    @bot.tree.command(name="resources", description="Find non-police crisis, respite and peer support options")
    async def resources_command(interaction: discord.Interaction, location: str, service: str = "Non-police crisis support"):
        await send_answer(bot, interaction, f"Location (city/region and country): {location}. Requested service: {service}. Prioritize non-police options. Verify coverage, hours, eligibility and stated police-involvement policy, or mark unknown.", "resources")

    @bot.tree.error
    async def command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
        logging.getLogger("recovery_bot").error("Discord command failed")
        message = "The command could not finish. Please try again."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


def main():
    settings = Settings.from_env()
    bot = RecoveryBot(settings)
    # Client.run owns the event loop and reconnects the outbound gateway session.
    bot.run(settings.discord_token, log_level=logging.WARNING)


if __name__ == "__main__":
    main()
