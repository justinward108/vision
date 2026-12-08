"""One browsable library for every skill and tool.

Skills and tools are the same catalog: every entry has a factual explanation,
the approach it comes from with that approach's description and qualities, and
a guided exercise. The browser lists entries; a dropdown opens the explanation;
the explanation carries a button that starts the exercise. Nothing here calls
paid AI.
"""
import math

import discord

from .catalog import (
    APPROACHES, BY_ID, PROBLEMS, PROBLEMS_BY_ID, WORKSHEETS_BY_ID,
    approach_card, form_for_worksheet, problem_intro, tool_card,
    tools_for_approach, tools_for_problem, worksheet_card,
)
from .exercises import ExerciseView, exercise_text
from .forms import WorksheetFormView, form_text

PAGE_SIZE = 12
CONTROL_TIMEOUT = 900  # Seconds before the buttons stop working.


def library_page(tools, page, title, intro=None):
    pages = max(1, math.ceil(len(tools) / PAGE_SIZE))
    rows = "\n".join(f"**{t['id']}** {t['name']}" for t in tools[(page - 1) * PAGE_SIZE:page * PAGE_SIZE])
    text = f"**{title} · page {page}/{pages}**\n" + (rows or "No matching entry. Try a name or an ID such as T21.")
    if intro:
        text += f"\n\n{intro}"
    return (
        text + "\n\nChoose an entry from the dropdown below to read what it is and what its approach is like, "
        "then start its exercise from the explanation. Use Previous / Next to browse. "
        "Buttons expire after 15 minutes; rerun the command to reopen."
    )


class LibraryView(discord.ui.View):
    """Paged, user-bound browser shared by /tools and /skills."""

    def __init__(self, user_id, tools, page=1, title="Library", intro=None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.tools = tuple(tools)
        self.page = page
        self.pages = max(1, math.ceil(len(self.tools) / PAGE_SIZE))
        self.title = title
        self.intro = intro
        self.previous.disabled = page <= 1
        self.next.disabled = page >= self.pages
        visible = self.tools[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
        if visible:
            self.add_item(LibraryEntrySelect(visible))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/tools` or `/skills` to open your own private list.", ephemeral=True)
            return False
        return True

    async def show(self, interaction, page):
        page = max(1, min(self.pages, page))
        # A fresh view gives each button a fixed destination, so duplicate clicks
        # cannot accidentally advance more than one page.
        await interaction.response.edit_message(
            content=library_page(self.tools, page, self.title, self.intro),
            view=LibraryView(self.user_id, self.tools, page, self.title, self.intro),
        )
        self.stop()

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.show(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        await self.show(interaction, self.page + 1)


class LibraryEntrySelect(discord.ui.Select):
    def __init__(self, tools):
        self.tools = tuple(tools)
        super().__init__(
            placeholder="Choose an entry to read its explanation",
            options=[discord.SelectOption(label=f"{t['id']} · {t['name']}"[:100], value=t["id"])
                     for t in tools],
            row=1,
        )

    async def callback(self, interaction):
        tool = BY_ID.get(self.values[0])
        if tool is None:
            await interaction.response.send_message(
                "That entry is no longer available. Run `/tools` to refresh the list.", ephemeral=True)
            return
        await interaction.response.send_message(
            tool_card(tool),
            view=ToolCardView(interaction.user.id, tool["id"]),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class ToolCardView(discord.ui.View):
    """Actions for one library entry's explanation: start its guided exercise."""

    def __init__(self, user_id, tool_id):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.tool_id = tool_id

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This explanation belongs to another user.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Start exercise", style=discord.ButtonStyle.primary)
    async def start_exercise(self, interaction, button):
        await interaction.response.send_message(
            exercise_text(self.tool_id, -1),
            view=ExerciseView(interaction.user.id, self.tool_id),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.stop()


def approach_page(approaches, page, title="Approaches"):
    pages = max(1, math.ceil(len(approaches) / PAGE_SIZE))
    rows = "\n".join(f"**{a['id']}** {a['name']}" for a in approaches[(page - 1) * PAGE_SIZE:page * PAGE_SIZE])
    text = f"**{title} · page {page}/{pages}**\n" + (rows or "No matching approach. Try CBT, IFS, DBT or ACT.")
    return (
        text + "\n\nChoose an approach from the dropdown below to read what it is, "
        "its qualities and its sources, then browse its skills and tools. "
        "Use Previous / Next to browse. Buttons expire after 15 minutes; rerun the command to reopen."
    )


class ApproachView(discord.ui.View):
    """Paged, user-bound browser for the therapy approaches."""

    def __init__(self, user_id, approaches, page=1, title="Approaches"):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.approaches = tuple(approaches)
        self.page = page
        self.pages = max(1, math.ceil(len(self.approaches) / PAGE_SIZE))
        self.title = title
        self.previous.disabled = page <= 1
        self.next.disabled = page >= self.pages
        visible = self.approaches[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
        if visible:
            self.add_item(ApproachSelect(visible))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/approach` to open your own private list.", ephemeral=True)
            return False
        return True

    async def show(self, interaction, page):
        page = max(1, min(self.pages, page))
        await interaction.response.edit_message(
            content=approach_page(self.approaches, page, self.title),
            view=ApproachView(self.user_id, self.approaches, page, self.title),
        )
        self.stop()

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.show(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        await self.show(interaction, self.page + 1)


class ApproachSelect(discord.ui.Select):
    def __init__(self, approaches):
        self.approaches = tuple(approaches)
        super().__init__(
            placeholder="Choose an approach to read about it",
            options=[discord.SelectOption(label=f"{a['id']} · {a['name']}"[:100], value=a["id"])
                     for a in approaches],
            row=1,
        )

    async def callback(self, interaction):
        approach = next((a for a in APPROACHES if a["id"] == self.values[0]), None)
        if approach is None:
            await interaction.response.send_message(
                "That approach is no longer available. Run `/approach` to refresh the list.", ephemeral=True)
            return
        await interaction.response.send_message(
            approach_card(approach),
            view=ApproachCardView(interaction.user.id, approach),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class ApproachCardView(discord.ui.View):
    """Actions for one approach's explanation: browse its skills and tools."""

    def __init__(self, user_id, approach):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.approach = approach

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This explanation belongs to another user.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Browse its tools", style=discord.ButtonStyle.primary)
    async def browse_tools(self, interaction, button):
        tools = tools_for_approach(self.approach["id"])
        if not tools:
            await interaction.response.send_message(
                f"No skills or tools in the library are tagged to **{self.approach['name']}** yet. "
                "Use `/faq` for the full saved answer on this approach, or `/ask` to research it.",
                ephemeral=True,
            )
            return
        title = f"Skills & tools · {self.approach['id']}"
        intro = f"**{self.approach['name']}** — {self.approach['description']}"
        await interaction.response.send_message(
            library_page(tools, 1, title, intro),
            view=LibraryView(interaction.user.id, tools, 1, title, intro),
            ephemeral=True,
        )
        self.stop()


class ProblemPickerView(discord.ui.View):
    """Choose a problem when /find could not match the description."""
    def __init__(self, user_id):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.add_item(ProblemSelect())

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/find` to open your own list.", ephemeral=True)
            return False
        return True


class ProblemSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(
            placeholder="Choose what you are struggling with",
            options=[discord.SelectOption(label=problem["name"][:100], value=problem["id"],
                                          description=problem["description"][:100])
                     for problem in PROBLEMS],
            row=0,
        )

    async def callback(self, interaction):
        problem = PROBLEMS_BY_ID[self.values[0]]
        tools = tools_for_problem(problem["id"])
        title = f"Help with {problem['name']}"
        intro = problem_intro(problem)
        await interaction.response.edit_message(
            content=library_page(tools, 1, title, intro),
            view=LibraryView(interaction.user.id, tools, 1, title, intro),
        )


def worksheet_page(sheets, page, title, intro=None):
    pages = max(1, math.ceil(len(sheets) / PAGE_SIZE))
    rows = "\n".join(
        f"**{s['id']}** {s['name']} ({s['discipline']})"
        + (" ✎" if form_for_worksheet(s["id"]) else "")
        for s in sheets[(page - 1) * PAGE_SIZE:page * PAGE_SIZE])
    text = f"**{title} · page {page}/{pages}**\n" + (rows or "No matching worksheet. Try a name, a topic or a discipline.")
    if intro:
        text += f"\n\n{intro}"
    return (
        text + "\n\nChoose a worksheet from the dropdown below to read what it is for and where to get it. "
        "✎ marks worksheets you can fill out here in Discord. "
        "Use Previous / Next to browse. Buttons expire after 15 minutes; rerun the command to reopen."
    )


class WorksheetView(discord.ui.View):
    """Paged, user-bound browser for the worksheet library."""

    def __init__(self, user_id, sheets, page=1, title="Worksheets", intro=None):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.sheets = tuple(sheets)
        self.page = page
        self.pages = max(1, math.ceil(len(self.sheets) / PAGE_SIZE))
        self.title = title
        self.intro = intro
        self.previous.disabled = page <= 1
        self.next.disabled = page >= self.pages
        visible = self.sheets[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
        if visible:
            self.add_item(WorksheetSelect(visible))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/worksheet` to open your own private list.", ephemeral=True)
            return False
        return True

    async def show(self, interaction, page):
        page = max(1, min(self.pages, page))
        await interaction.response.edit_message(
            content=worksheet_page(self.sheets, page, self.title, self.intro),
            view=WorksheetView(self.user_id, self.sheets, page, self.title, self.intro),
        )
        self.stop()

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.show(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        await self.show(interaction, self.page + 1)


class WorksheetSelect(discord.ui.Select):
    def __init__(self, sheets):
        self.sheets = tuple(sheets)
        super().__init__(
            placeholder="Choose a worksheet to read about it",
            options=[discord.SelectOption(label=f"{s['id']} · {s['name']}"[:100], value=s["id"])
                     for s in sheets],
            row=1,
        )

    async def callback(self, interaction):
        sheet = WORKSHEETS_BY_ID.get(self.values[0])
        if sheet is None:
            await interaction.response.send_message(
                "That worksheet is no longer available. Run `/worksheet` to refresh the list.", ephemeral=True)
            return
        view = WorksheetCardView(interaction.user.id, sheet)
        await interaction.response.send_message(
            worksheet_card(sheet), view=view if view.children else None,
            ephemeral=True, allowed_mentions=discord.AllowedMentions.none(),
        )


class FillFormButton(discord.ui.Button):
    """Start the interactive version of a worksheet from its explanation."""

    def __init__(self, user_id, form):
        super().__init__(label="Fill out in Discord", style=discord.ButtonStyle.primary)
        self.user_id = user_id
        self.form = form

    async def callback(self, interaction):
        await interaction.response.send_message(
            form_text(self.form, -1),
            view=WorksheetFormView(interaction.user.id, self.form),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.view.stop()


class StartExerciseButton(discord.ui.Button):
    """Start the guided exercise for a worksheet's single related tool."""

    def __init__(self, user_id, tool_id):
        super().__init__(label="Start exercise", style=discord.ButtonStyle.secondary)
        self.user_id = user_id
        self.tool_id = tool_id

    async def callback(self, interaction):
        await interaction.response.send_message(
            exercise_text(self.tool_id, -1),
            view=ExerciseView(interaction.user.id, self.tool_id),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.view.stop()


class WorksheetCardView(discord.ui.View):
    """Actions for one worksheet's explanation: fill it out here, or start its exercise."""

    def __init__(self, user_id, sheet):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.sheet = sheet
        form = form_for_worksheet(sheet["id"])
        if form is not None:
            self.add_item(FillFormButton(user_id, form))
        if len(sheet.get("tool_ids", [])) == 1:
            self.add_item(StartExerciseButton(user_id, sheet["tool_ids"][0]))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This explanation belongs to another user.", ephemeral=True)
            return False
        return True


class WorksheetSearchView(discord.ui.View):
    """Offer a paid web search when the saved library has no match."""

    def __init__(self, user_id, search):
        super().__init__(timeout=CONTROL_TIMEOUT)
        self.user_id = user_id
        self.search = search

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/worksheet` to search for yourself.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Search the web", style=discord.ButtonStyle.primary)
    async def search_web(self, interaction, button):
        from .app import send_answer  # Local import: app imports this module.
        await send_answer(
            interaction.client, interaction,
            f"Find a worksheet or resource for: {self.search}. Verify whether it is a direct download, "
            "a web page, or requires payment/registration. Prefer official or reputable sources.",
            "worksheet",
            display_question=f"Find a worksheet or resource for: {self.search}",
        )
        self.stop()
