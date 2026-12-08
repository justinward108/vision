import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from recovery_bot.app import RecoveryBot
from recovery_bot.catalog import (
    APPROACHES, APPROACHES_BY_ID, TOOLS, approach_card, find_approach, find_tools,
    tool_card, tools_for_approach,
)
from recovery_bot.exercises import ExerciseView
from recovery_bot.faq import FAQS
from recovery_bot.library import (
    PAGE_SIZE, ApproachCardView, ApproachView, LibraryEntrySelect, LibraryView,
    ToolCardView, approach_page, library_page,
)


class ApproachDataTests(unittest.TestCase):
    def test_approach_card_labels_the_approach(self):
        card = approach_card(APPROACHES_BY_ID["IFS"])
        self.assertTrue(card.startswith("**Approach: Internal Family Systems (IFS)**"))
        self.assertLess(len(card), 2000)

    def test_every_tool_approach_has_a_factual_entry(self):
        faq_questions = {entry["question"] for entry in FAQS}
        for approach in APPROACHES:
            self.assertTrue(approach["id"])
            self.assertTrue(approach["name"])
            self.assertTrue(approach["description"].strip())
            self.assertGreaterEqual(len(approach["description"]), 300)
            self.assertGreaterEqual(len(approach["qualities"]), 4)
            for quality in approach["qualities"]:
                self.assertTrue(quality.strip())
            self.assertTrue(approach["sources"])
            for source in approach["sources"]:
                self.assertTrue(source["url"].startswith("https://"))
            self.assertIn(approach["faq_question"], faq_questions)
            self.assertLess(len(approach_card(approach)), 2000)
        used = {a for tool in TOOLS for a in tool.get("approaches", [])}
        self.assertEqual(used - set(APPROACHES_BY_ID), set())

    def test_tool_cards_carry_approach_facts_and_stay_within_limits(self):
        for tool in TOOLS:
            card = tool_card(tool)
            self.assertLess(len(card), 2000, tool["id"])
            for approach_id in tool.get("approaches", ["General"]):
                approach = APPROACHES_BY_ID[approach_id]
                self.assertIn(approach["name"], card)
                self.assertIn(approach["qualities"][0], card)
            self.assertIn("not exclusive ownership", card)

    def test_find_approach_matches_id_then_name(self):
        self.assertEqual([a["id"] for a in find_approach("ifs")], ["IFS"])
        self.assertEqual([a["id"] for a in find_approach("cognitive")], ["CBT", "CPT", "MBCT"])
        self.assertEqual([a["id"] for a in find_approach("general coping")], ["General"])
        self.assertEqual(find_approach("not a real approach"), [])
        self.assertEqual(find_approach(""), [])

    def test_tools_for_approach_counts(self):
        self.assertEqual(len(tools_for_approach("CBT")), 7)
        self.assertEqual(len(tools_for_approach("cbt")), 7)
        self.assertEqual(tools_for_approach("IFS"), [])


class LibraryViewTests(unittest.IsolatedAsyncioTestCase):
    def _interaction(self, user_id=1):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            response=SimpleNamespace(send_message=AsyncMock(), edit_message=AsyncMock()),
        )

    async def test_selection_shows_explanation_with_approach_facts_and_exercise_button(self):
        tools = find_tools("")
        for page in range(1, 4):
            view = LibraryView(1, tools, page, "Skills & tools")
            select = next(item for item in view.children if hasattr(item, "options"))
            self.assertEqual(len(select.options), len(tools[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]))
            for i, tool in enumerate(select.tools):
                select._values = [tool["id"]]
                interaction = self._interaction()
                await select.callback(interaction)
                call = interaction.response.send_message.call_args
                self.assertTrue(call.kwargs["ephemeral"])
                self.assertIn(tool["name"], call.args[0])
                self.assertIn("Qualities:", call.args[0])
                card_view = call.kwargs["view"]
                self.assertIsInstance(card_view, ToolCardView)
                self.assertEqual(card_view.tool_id, tool["id"])
            view.stop()

    async def test_start_exercise_button_opens_the_walkthrough(self):
        view = ToolCardView(1, "T21")
        interaction = self._interaction()
        await view.start_exercise.callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("T21", call.args[0])
        exercise_view = call.kwargs["view"]
        self.assertIsInstance(exercise_view, ExerciseView)
        self.assertEqual((exercise_view.tool_id, exercise_view.step), ("T21", -1))

    async def test_navigation_boundaries_and_duplicate_clicks(self):
        view = LibraryView(1, find_tools(""))
        self.assertTrue(view.previous.disabled)
        self.assertFalse(view.next.disabled)
        interaction = self._interaction()
        for _ in range(2):
            await view.next.callback(interaction)
            args = interaction.response.edit_message.call_args.kwargs
            self.assertEqual(args["view"].page, 2)
            self.assertIn("page 2/6", args["content"])
        await args["view"].next.callback(interaction)
        last = interaction.response.edit_message.call_args.kwargs["view"]
        self.assertEqual(last.page, 3)
        await last.previous.callback(interaction)
        self.assertEqual(interaction.response.edit_message.call_args.kwargs["view"].page, 2)

    async def test_only_original_user_can_navigate_or_start_an_exercise(self):
        view = LibraryView(1, find_tools(""))
        interaction = self._interaction(user_id=2)
        self.assertFalse(await view.interaction_check(interaction))
        self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])
        interaction.user.id = 1
        self.assertTrue(await view.interaction_check(interaction))
        card = ToolCardView(1, "T21")
        stranger = self._interaction(user_id=2)
        self.assertFalse(await card.interaction_check(stranger))

    async def test_empty_results_and_full_library_pages_fit_discord_limits(self):
        self.assertIn("No matching entry", library_page([], 1, "Skills & tools"))
        self.assertEqual(len(LibraryView(1, []).children), 2)  # Previous/Next only, no select.
        tools = find_tools("")
        pages = math.ceil(len(tools) / PAGE_SIZE)
        for page in range(1, pages + 1):
            self.assertLess(len(library_page(tools, page, "Skills & tools")), 2000)
        for approach in APPROACHES:
            subset = [t for t in tools if approach["id"] in t.get("approaches", [])]
            if subset:
                intro = f"**{approach['name']}** — {approach['description']}"
                self.assertLess(len(library_page(subset, 1, "Skills & tools", intro)), 2000)


class LibraryCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        from recovery_bot.config import Settings
        self.settings = Settings(
            discord_token="fake-discord-token", openai_key="fake-openai-key",
            state_path=Path(self.temp.name) / "usage.sqlite3", daily_limit=1,
        )
        self.bot = RecoveryBot(self.settings)

    async def asyncTearDown(self):
        await self.bot.close()

    def _interaction(self):
        interaction = AsyncMock()
        interaction.user.id = 100
        return interaction

    async def test_tools_command_sends_clickable_library(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("tools").callback(interaction)
        kwargs = interaction.response.send_message.call_args.kwargs
        self.assertTrue(kwargs["ephemeral"])
        self.assertLess(len(interaction.response.send_message.call_args.args[0]), 2000)
        self.assertIsInstance(kwargs["view"], LibraryView)
        self.assertEqual(kwargs["view"].pages, 6)

    async def test_skills_command_shows_approach_facts_above_its_list(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("skills").callback(interaction, "REBT")
        content = interaction.response.send_message.call_args.args[0]
        self.assertIn("Rational Emotive Behavior Therapy", content)
        self.assertIn("Albert Ellis", content)
        self.assertLess(len(content), 2000)
        self.assertIsInstance(
            interaction.response.send_message.call_args.kwargs["view"], LibraryView)
        unknown = self._interaction()
        await self.bot.tree.get_command("skills").callback(unknown, "Nope")
        self.assertIn("No matching approach", unknown.response.send_message.call_args.args[0])

    async def test_tool_and_skill_commands_show_the_card_with_an_exercise_button(self):
        for name in ("tool", "skill"):
            interaction = self._interaction()
            await self.bot.tree.get_command(name).callback(interaction, "T21")
            call = interaction.response.send_message.call_args
            self.assertIn("Cognitive Behavioral Therapy", call.args[0])
            self.assertIn("Qualities:", call.args[0])
            self.assertIsInstance(call.kwargs["view"], ToolCardView)

    async def test_no_match_replies_echo_what_was_typed(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("tool").callback(interaction, "not a real tool")
        self.assertIn('"not a real tool"', interaction.response.send_message.call_args.args[0])
        missing = self._interaction()
        await self.bot.tree.get_command("exercise").callback(missing, "not a real tool")
        self.assertIn('"not a real tool"', missing.response.send_message.call_args.args[0])

    async def test_tools_search_echoes_the_search(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("tools").callback(interaction, "urge")
        self.assertIn('matching "urge"', interaction.response.send_message.call_args.args[0])

    async def test_ambiguous_exercise_name_opens_a_picker_instead_of_an_error(self):
        self.assertGreater(len(find_tools("cbt")), 1)
        interaction = self._interaction()
        await self.bot.tree.get_command("exercise").callback(interaction, "cbt")
        call = interaction.response.send_message.call_args
        self.assertIn("Several entries match", call.args[0])
        self.assertIsInstance(call.kwargs["view"], LibraryView)
        missing = self._interaction()
        await self.bot.tree.get_command("exercise").callback(missing, "not a real tool")
        self.assertIn("Choose a skill or tool ID", missing.response.send_message.call_args.args[0])

    async def test_faq_command_has_no_question_option(self):
        command = self.bot.tree.get_command("faq")
        self.assertEqual([p.name for p in command.parameters], ["page"])
        interaction = self._interaction()
        await command.callback(interaction)
        kwargs = interaction.response.send_message.call_args.kwargs
        self.assertTrue(kwargs["ephemeral"])


class ApproachCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        from recovery_bot.config import Settings
        self.settings = Settings(
            discord_token="fake-discord-token", openai_key="fake-openai-key",
            state_path=Path(self.temp.name) / "usage.sqlite3", daily_limit=1,
        )
        self.bot = RecoveryBot(self.settings)

    async def asyncTearDown(self):
        await self.bot.close()

    def _interaction(self):
        interaction = AsyncMock()
        interaction.user.id = 100
        return interaction

    def _simple(self, user_id=1):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            response=SimpleNamespace(send_message=AsyncMock(), edit_message=AsyncMock()),
        )

    async def test_approach_command_lists_all_seventeen_across_two_pages(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("approach").callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertLess(len(call.args[0]), 2000)
        self.assertIn("Internal Family Systems", call.args[0])
        self.assertIn("page 1/2", call.args[0])
        view = call.kwargs["view"]
        self.assertIsInstance(view, ApproachView)
        self.assertEqual(view.pages, 2)
        page_two = self._interaction()
        await self.bot.tree.get_command("approach").callback(page_two, "", 2)
        self.assertIn("Contingency Management", page_two.response.send_message.call_args.args[0])
        self.assertIn("page 2/2", page_two.response.send_message.call_args.args[0])

    async def test_named_approach_shows_its_card_with_a_tools_button(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("approach").callback(interaction, "IFS")
        call = interaction.response.send_message.call_args
        self.assertIn("Internal Family Systems", call.args[0])
        self.assertIn("Managers, Firefighters and Exiles", call.args[0])
        self.assertLess(len(call.args[0]), 2000)
        view = call.kwargs["view"]
        self.assertIsInstance(view, ApproachCardView)
        self.assertEqual(view.approach["id"], "IFS")

    async def test_partial_name_opens_a_picker_and_unknown_names_say_so(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("approach").callback(interaction, "cognitive")
        call = interaction.response.send_message.call_args
        self.assertIsInstance(call.kwargs["view"], ApproachView)
        self.assertEqual(len(call.kwargs["view"].approaches), 3)
        missing = self._interaction()
        await self.bot.tree.get_command("approach").callback(missing, "not a real approach")
        self.assertIn('No approach matches "not a real approach"', missing.response.send_message.call_args.args[0])

    async def test_dropdown_selection_shows_the_approach_card(self):
        view = ApproachView(1, APPROACHES, 1, "Approaches")
        select = next(item for item in view.children if hasattr(item, "options"))
        select._values = ["DBT"]
        interaction = self._simple()
        await select.callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertIn("Dialectical Behavior Therapy", call.args[0])
        self.assertIn("mindfulness, distress tolerance", call.args[0])
        self.assertIsInstance(call.kwargs["view"], ApproachCardView)
        view.stop()

    async def test_browse_tools_opens_the_library_when_tools_exist(self):
        view = ApproachCardView(1, APPROACHES_BY_ID["CBT"])
        interaction = self._simple()
        await view.browse_tools.callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("Skills & tools · CBT", call.args[0])
        self.assertIsInstance(call.kwargs["view"], LibraryView)
        self.assertEqual(len(call.kwargs["view"].tools), 7)

    async def test_browse_tools_is_honest_when_no_tools_are_tagged_yet(self):
        self.assertIn("**IFS** Internal Family Systems (IFS)", approach_page(APPROACHES, 1, "Approaches"))
        view = ApproachCardView(1, APPROACHES_BY_ID["IFS"])
        interaction = self._simple()
        await view.browse_tools.callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertIn("No skills or tools", call.args[0])
        self.assertIn("tagged to", call.args[0])

    async def test_only_original_user_can_browse_an_approach(self):
        view = ApproachView(1, APPROACHES, 1, "Approaches")
        stranger = self._simple(user_id=2)
        self.assertFalse(await view.interaction_check(stranger))
        self.assertTrue(stranger.response.send_message.call_args.kwargs["ephemeral"])
        card = ApproachCardView(1, APPROACHES_BY_ID["CBT"])
        self.assertFalse(await card.interaction_check(stranger))


if __name__ == "__main__":
    unittest.main()
