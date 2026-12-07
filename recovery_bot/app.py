"""Outbound Discord Gateway client. No HTTP listener or local TCP port."""
import logging
import math
from datetime import datetime, timezone

import aiohttp
import discord
from discord import app_commands

from .answers import AnswerService, AnswerUnavailable, split_answer
from .budget import Budget, BudgetExceeded
from .catalog import (
    APPROACHES, DISCIPLINES, PROBLEMS, PROGRAMS, WORKSHEETS, WORKSHEET_FORMS,
    WORKSHEETS_BY_ID, find_tools, find_worksheets, form_for_worksheet,
    match_problems, problem_intro, tool_card, tools_for_problem,
)
from .config import Settings
from .exercises import ExerciseView, exercise_text
from .forms import WorksheetFormView, form_text
from .faq import FAQS, current_entry
from .library import (
    PAGE_SIZE, LibraryView, ProblemPickerView, ToolCardView,
    WorksheetSearchView, WorksheetView, library_page, worksheet_page,
)
from .pagination import FAQPages, faq_page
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


async def send_answer(bot: RecoveryBot, interaction: discord.Interaction, question: str, kind: str, preface: str | None = None):
    if possible_emergency(question):
        await interaction.response.send_message(EMERGENCY_MESSAGE, ephemeral=True)
        return
    if preface:
        # Show saved text immediately (for example, an exercise step's clarification),
        # then follow with the sourced answer.
        await interaction.response.send_message(preface, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
    else:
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
            "**Vision**\n`/tools` and `/skills` browse one library of 64 skills and tools. "
            "Choose any entry to read what it is, what its approach is like, and start its guided exercise. "
            "`/tool` and `/skill` explain one entry directly. "
            "`/find` matches a problem you describe, like urges or anxiety, to skills and exercises. "
            "`/faq` lists saved answers that use no paid AI lookup, including CBT, REBT, DBT, ACT, IFS and other schools of therapy. "
            "`/steps` and `/traditions` link to program literature; `/just-for-today` finds daily readings. "
            "`/exercise` walks through a skill or tool step by step: type your answers and Vision shows them back to you. `/worksheet` searches the worksheet library by name and discipline. Worksheets marked ✎ can be filled out with `/fill`. "
            "`/side-effects` and `/interactions` research medicines. "
            "`/ask` explains recovery programs (12-step, secular and faith-based), "
            "treatments and mental-health information. `/medication` "
            "looks up uses, common off-label uses and side effects. `/resources` "
            "looks for non-police crisis and peer services.\n\n"
            "Replies are visible only to you in Discord. Saved answers stay local. Other `/ask` questions, "
            "`/medication`, `/resources` and `/worksheet`'s web search go to OpenAI and may lead "
            "to web searches. Omit identifying details. The bot stores usage counts, "
            "not question text or exercise answers. Discord and OpenAI have their "
            "own data policies. Exercise and worksheet answers are shown back to you in the private "
            "message and kept in memory only while it is open; they are never "
            "saved or sent to OpenAI. A question typed into Clarify is sent to OpenAI.\n\n"
            "This is general information. It cannot monitor safety or dispatch help. "
            "In immediate medical danger, seek urgent medical care.\n\n"
            f"AI limits are {bot.settings.daily_limit} questions per UTC day for this bot "
            f"and {bot.settings.user_daily_limit} per person. "
            f"{bot.settings.off_topic_threshold} off-topic questions within {bot.settings.off_topic_window_minutes} minutes "
            f"pause AI questions for {bot.settings.off_topic_cooldown_minutes} minutes. "
            "Tools, exercises and worksheets do not use AI; only questions typed into Clarify do.",
            ephemeral=True,
        )

    @bot.tree.command(name="faq", description="Browse source-checked common answers without using paid AI")
    async def faq_command(interaction: discord.Interaction, page: int = 1):
        today = datetime.now(timezone.utc).date()
        questions = [entry["question"] for entry in FAQS if current_entry(entry, today)]
        pages = max(1, math.ceil(len(questions) / 12))
        if not 1 <= page <= pages:
            await interaction.response.send_message(f"Choose a page from 1 to {pages}.", ephemeral=True)
            return
        await interaction.response.send_message(
            faq_page(questions, page),
            view=FAQPages(interaction.user.id, questions, page),
            ephemeral=True,
        )

    async def program_autocomplete(interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=p["name"][:100], value=p["name"])
                for p in PROGRAMS if any(current.casefold() in v.casefold()
                for v in [p["name"], *p["aliases"]])][:25]

    async def program_resource(interaction, program, resource):
        matches = [p for p in PROGRAMS if program.strip().casefold()
                   in [v.casefold() for v in [p["name"], *p["aliases"]]]]
        if len(matches) != 1:
            await interaction.response.send_message("Choose a program from autocomplete. Use `/ask` for a fellowship not listed yet.", ephemeral=True)
            return
        chosen = matches[0]
        if resource in {"steps", "traditions"} and not chosen["twelve_step"]:
            await interaction.response.send_message(
                f"**{chosen['name']}** is not cataloged as a Twelve-Step fellowship. Its own framework is available at {chosen['url']}. Use `/ask` to explain it.", ephemeral=True)
            return
        url = chosen.get(resource + "_url")
        if url:
            title = chosen.get("daily_title", "Official " + resource) if resource == "daily" else "Official " + resource
            note = ("The publisher's page supplies the reading and controls its displayed date/time zone. This links to the reading; it does not copy it or claim it was fetched today."
                    if resource == "daily" else "Open the official source for this fellowship's wording. Use `/ask` for a sourced explanation of a specific step or tradition.")
            await interaction.response.send_message(f"**{chosen['name']} · {title}**\n{url}\n\n{note}\nNo paid AI lookup used.", ephemeral=True)
        else:
            await send_answer(bot, interaction,
                f"For {chosen['name']} ({chosen['url']}), find the official {resource if resource != 'daily' else 'daily reading such as Just for Today'}. Link to its official source without reproducing full copyrighted text. Do not substitute another fellowship. Verify availability and access requirements; if none can be verified, say so. For daily readings verify the displayed date and timezone rather than assuming UTC means the publisher's today.", "information")

    @bot.tree.command(name="steps", description="Get a program's official steps source")
    @app_commands.autocomplete(program=program_autocomplete)
    async def steps_command(interaction: discord.Interaction, program: str):
        await program_resource(interaction, program, "steps")

    @bot.tree.command(name="traditions", description="Get a program's official traditions source")
    @app_commands.autocomplete(program=program_autocomplete)
    async def traditions_command(interaction: discord.Interaction, program: str):
        await program_resource(interaction, program, "traditions")

    @bot.tree.command(name="just-for-today", description="Find a program's official daily reading")
    @app_commands.autocomplete(program=program_autocomplete)
    async def daily_command(interaction: discord.Interaction, program: str):
        await program_resource(interaction, program, "daily")

    @bot.tree.command(name="tools", description="Browse the skills and tools library by name")
    async def tools_command(interaction: discord.Interaction, search: str = "", page: int = 1):
        tools = find_tools(search)
        pages = max(1, math.ceil(len(tools) / PAGE_SIZE))
        if not 1 <= page <= pages:
            await interaction.response.send_message(f"Choose a page from 1 to {pages}.", ephemeral=True)
            return
        await interaction.response.send_message(
            library_page(tools, page, "Skills & tools"),
            view=LibraryView(interaction.user.id, tools, page, "Skills & tools"),
            ephemeral=True,
        )

    @bot.tree.command(name="tool", description="Explain a library entry and show its original source")
    @app_commands.autocomplete(tool=autocomplete)
    async def tool_command(interaction: discord.Interaction, tool: str):
        matches = find_tools(tool)
        if len(matches) != 1:
            await interaction.response.send_message("Choose a tool ID from `/tools`.", ephemeral=True)
            return
        await interaction.response.send_message(
            tool_card(matches[0]),
            view=ToolCardView(interaction.user.id, matches[0]["id"]),
            ephemeral=True,
        )

    @bot.tree.command(name="exercise", description="Walk through a chosen skill or tool step by step, with your answers shown back to you")
    @app_commands.autocomplete(tool=autocomplete)
    async def exercise_command(interaction: discord.Interaction, tool: str):
        matches = find_tools(tool)
        if len(matches) == 1:
            tool_id = matches[0]["id"]
            await interaction.response.send_message(
                exercise_text(tool_id, -1), view=ExerciseView(interaction.user.id, tool_id), ephemeral=True,
            )
        elif matches:
            await interaction.response.send_message(
                library_page(matches, 1, "Skills & tools",
                             "Several entries match. Choose one below to read its explanation, then start its exercise."),
                view=LibraryView(interaction.user.id, matches, 1, "Skills & tools"),
                ephemeral=True,
            )
        else:
            await interaction.response.send_message("Choose a skill or tool ID from `/tools`.", ephemeral=True)
            return

    async def problem_autocomplete(interaction: discord.Interaction, current: str):
        current = current.casefold()
        return [app_commands.Choice(name=p["name"][:100], value=p["name"])
                for p in PROBLEMS if not current or current in p["name"].casefold()
                or any(current in alias.casefold() for alias in p["aliases"])][:25]

    @bot.tree.command(name="find", description="Describe what you are struggling with and find matching skills and exercises")
    @app_commands.autocomplete(problem=problem_autocomplete)
    async def find_command(interaction: discord.Interaction, problem: str):
        if possible_emergency(problem):
            await interaction.response.send_message(EMERGENCY_MESSAGE, ephemeral=True)
            return
        matches = match_problems(problem)
        if matches:
            chosen = matches[0][0]
            tools = tools_for_problem(chosen["id"])
            title = f"Help with {chosen['name']}"
            intro = problem_intro(chosen)
            others = [p["name"] for p, _ in matches[1:3]]
            if others:
                intro += f"\n\nAlso related: {', '.join(others)}. Run `/find` with one of those for its entries."
            await interaction.response.send_message(
                library_page(tools, 1, title, intro),
                view=LibraryView(interaction.user.id, tools, 1, title, intro),
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "Vision could not match that description to a problem it knows. Choose one below to see its skills and exercises.",
            view=ProblemPickerView(interaction.user.id),
            ephemeral=True,
        )

    @bot.tree.command(name="ask", description="Get cited recovery or mental-health information")
    async def ask_command(interaction: discord.Interaction, question: str):
        await send_answer(bot, interaction, question, "information")

    @bot.tree.command(name="side-effects", description="Research a medicine's common and serious side effects")
    async def side_effects_command(interaction: discord.Interaction, medicine: str, country: str, formulation: str = "Unspecified"):
        await send_answer(bot, interaction, f"Side effects lookup. Medicine: {medicine}. Country: {country}. Formulation: {formulation}. Identify the active ingredient and clarify ambiguity before answering. Separate common effects from serious warning signs, cite current labeling, and do not diagnose a symptom or suggest a medication change.", "medication")

    @bot.tree.command(name="interactions", description="Research possible interactions; not an exhaustive safety check")
    async def interactions_command(interaction: discord.Interaction, medicines: str, country: str):
        await send_answer(bot, interaction, f"Interaction lookup. Medicines and other products entered: {medicines}. Country: {country}. Require at least two clearly identified active ingredients/products; otherwise ask for clarification. Include OTC products, supplements and alcohol if supplied. Identify ambiguous brands/formulations rather than guessing. Examine each pair and any documented combined risks; identify which pairs could not be verified. Explain documented interaction, evidence and uncertainty with citations. This is a limited information lookup, not a comprehensive interaction database or a declaration of safety. No verified interaction found does not mean safe. Ask a pharmacist or prescriber to review the full list. Do not recommend starting/stopping drugs, changing doses, or timing workarounds.", "medication")

    @bot.tree.command(name="skills", description="Browse the skills and tools library by approach")
    async def skills_command(interaction: discord.Interaction, approach: str = "", page: int = 1):
        aliases = {"smart recovery": "SMART", "general coping": "General", "solution focused": "SFBT", "motivational interviewing": "MI"}
        approach = aliases.get(approach.strip().casefold(), approach.strip())
        tools = [t for t in find_tools("") if not approach or approach.casefold() in [a.casefold() for a in t["approaches"]]]
        if approach and not tools:
            await interaction.response.send_message("No matching approach. Try CBT, REBT, DBT, ACT, SMART, MI, SFBT or General.", ephemeral=True)
            return
        pages = max(1, math.ceil(len(tools) / PAGE_SIZE))
        if not 1 <= page <= pages:
            await interaction.response.send_message(f"Choose a page from 1 to {pages}.", ephemeral=True)
            return
        intro = None
        if approach:
            entry = next((a for a in APPROACHES if a["id"].casefold() == approach.casefold()), None)
            if entry:
                intro = f"**{entry['name']}** — {entry['description']}"
        title = f"Skills & tools · {approach or 'All'}"
        await interaction.response.send_message(
            library_page(tools, page, title, intro),
            view=LibraryView(interaction.user.id, tools, page, title, intro),
            ephemeral=True,
        )

    @bot.tree.command(name="skill", description="Explain a named skill or tool; research skills outside the saved library")
    @app_commands.autocomplete(name=autocomplete)
    async def skill_command(interaction: discord.Interaction, name: str):
        matches = find_tools(name) if name.strip() else []
        if len(matches) == 1:
            await interaction.response.send_message(
                tool_card(matches[0]),
                view=ToolCardView(interaction.user.id, matches[0]["id"]),
                ephemeral=True,
            )
        elif matches:
            await interaction.response.send_message(
                library_page(matches, 1, "Skills & tools",
                             "Several entries match. Choose one below to read its explanation, then start its exercise."),
                view=LibraryView(interaction.user.id, matches, 1, "Skills & tools"),
                ephemeral=True,
            )
        elif not name.strip():
            await interaction.response.send_message("Enter a skill name or ID.", ephemeral=True)
        else:
            await send_answer(bot, interaction, f"Explain the user-selected coping skill: {name}. Verify its source and method, describe its purpose and neutral steps without filling personal entries or suggesting what to write. Distinguish a skill from full treatment and explain limitations. Do not attribute general coping methods exclusively to one program.", "information")

    @bot.tree.command(name="medication", description="Look up approved and common off-label uses, side effects and warnings")
    async def medication_command(interaction: discord.Interaction, name: str, country: str, question: str = "Uses, side effects and warnings"):
        await send_answer(bot, interaction, f"Medication: {name}. Country: {country}. Question: {question}", "medication")

    async def discipline_autocomplete(interaction: discord.Interaction, current: str):
        current = current.casefold()
        return [app_commands.Choice(name=d, value=d)
                for d in DISCIPLINES if not current or current in d.casefold()][:25]

    @bot.tree.command(name="worksheet", description="Search the worksheet library by name, topic or discipline")
    @app_commands.autocomplete(discipline=discipline_autocomplete)
    async def worksheet_command(interaction: discord.Interaction, search: str = "", discipline: str = "", page: int = 1):
        sheets = find_worksheets(search, discipline)
        if not sheets:
            wanted = f"\"{search}\"" if search else "that"
            if discipline:
                wanted += f" in {discipline}"
            await interaction.response.send_message(
                f"No worksheet in the saved library matches {wanted}. Use the button below to search the web "
                "instead (uses AI allowance), or try a different name, topic or discipline.",
                view=WorksheetSearchView(interaction.user.id, search or discipline),
                ephemeral=True,
            )
            return
        pages = max(1, math.ceil(len(sheets) / PAGE_SIZE))
        if not 1 <= page <= pages:
            await interaction.response.send_message(f"Choose a page from 1 to {pages}.", ephemeral=True)
            return
        title = "Worksheets" + (f" · {discipline}" if discipline else "")
        await interaction.response.send_message(
            worksheet_page(sheets, page, title),
            view=WorksheetView(interaction.user.id, sheets, page, title),
            ephemeral=True,
        )

    async def form_autocomplete(interaction: discord.Interaction, current: str):
        current = current.casefold()
        choices = []
        for form in WORKSHEET_FORMS:
            sheet = WORKSHEETS_BY_ID[form["worksheet_id"]]
            label = f"{sheet['id']} · {sheet['name']}"
            if not current or current in label.casefold():
                choices.append(app_commands.Choice(name=label[:100], value=sheet["id"]))
        return choices[:25]

    @bot.tree.command(name="fill", description="Fill out an interactive worksheet here in Discord, one question at a time")
    @app_commands.autocomplete(worksheet=form_autocomplete)
    async def fill_command(interaction: discord.Interaction, worksheet: str):
        key = worksheet.strip().casefold()
        form = next(
            (candidate for candidate in WORKSHEET_FORMS
             if key in (WORKSHEETS_BY_ID[candidate["worksheet_id"]]["id"].casefold(),
                        WORKSHEETS_BY_ID[candidate["worksheet_id"]]["name"].casefold())),
            None,
        )
        if form is not None:
            await interaction.response.send_message(
                form_text(form, -1), view=WorksheetFormView(interaction.user.id, form), ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return
        sheet = next((item for item in WORKSHEETS
                      if key in (item["id"].casefold(), item["name"].casefold())), None)
        if sheet is not None:
            await interaction.response.send_message(
                f"**{sheet['id']} · {sheet['name']}** doesn't have an interactive version yet. "
                "Use `/worksheet` to read about it or open its link.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "Choose a worksheet from autocomplete. Only worksheets marked ✎ in `/worksheet` can be filled out here.",
            ephemeral=True,
        )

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
