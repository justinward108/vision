import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from recovery_bot.app import RecoveryBot
from recovery_bot.catalog import (
    BY_ID, DISCIPLINES, WORKSHEETS, WORKSHEETS_BY_ID,
    find_worksheets, form_for_worksheet, worksheet_card,
)
from recovery_bot.config import Settings
from recovery_bot.library import (
    PAGE_SIZE, FillFormButton, StartExerciseButton, ToolCardView, WorksheetCardView,
    WorksheetSearchView, WorksheetSelect, WorksheetView, worksheet_page,
)

ACCESS = {"Free web page", "Free PDF download", "Free with account", "Free index page"}
REQUIRED_TOPICS = ["triggers", "cravings", "relapse prevention", "coping strategies",
                   "cognitive distortions", "values", "motivation", "boundaries",
                   "recovery planning"]


class WorksheetDataTests(unittest.TestCase):
    def test_worksheets_are_complete_and_link_to_real_tools(self):
        ids = [sheet["id"] for sheet in WORKSHEETS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(WORKSHEETS), 30)
        for sheet in WORKSHEETS:
            self.assertTrue(sheet["name"])
            self.assertTrue(sheet["description"].strip())
            self.assertIn(sheet["discipline"], DISCIPLINES)
            self.assertTrue(sheet["topics"])
            self.assertTrue(sheet["source_url"].startswith("https://"))
            self.assertTrue(sheet["source_name"])
            self.assertIn(sheet["access"], ACCESS)
            for tool_id in sheet["tool_ids"]:
                self.assertIn(tool_id, BY_ID, sheet["id"])
            self.assertLess(len(worksheet_card(sheet)), 2000, sheet["id"])
        for topic in REQUIRED_TOPICS:
            matches = [s for s in WORKSHEETS if topic in s["topics"]]
            self.assertGreaterEqual(len(matches), 2, topic)

    def test_search_by_name_topic_discipline_and_id(self):
        self.assertEqual(len(find_worksheets()), len(WORKSHEETS))
        self.assertEqual({s["id"] for s in find_worksheets("urge")}, {"W05", "W06", "W07", "W26"})
        self.assertEqual([s["id"] for s in find_worksheets("sleep")], ["W32"])
        self.assertEqual([s["id"] for s in find_worksheets("W13")], ["W13"])
        cbt = find_worksheets(discipline="CBT")
        self.assertEqual(len(cbt), 8)
        self.assertTrue(all(s["discipline"] == "CBT" for s in cbt))
        self.assertEqual({s["id"] for s in find_worksheets("boundaries", "DBT")},
                         {"W23", "W24", "W25"})
        self.assertEqual(find_worksheets("nonexistent worksheet"), [])
        self.assertEqual(find_worksheets(discipline="REBT"), [])


class WorksheetViewTests(unittest.IsolatedAsyncioTestCase):
    def _interaction(self, user_id=1):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            response=SimpleNamespace(send_message=AsyncMock(), edit_message=AsyncMock()),
        )

    async def test_selection_shows_card_and_actions_for_single_tool_sheets(self):
        sheets = find_worksheets()
        view = WorksheetView(1, sheets, 1)
        select = next(item for item in view.children if hasattr(item, "options"))
        for i, sheet in enumerate(select.sheets):
            select._values = [sheet["id"]]
            interaction = self._interaction()
            await select.callback(interaction)
            call = interaction.response.send_message.call_args
            self.assertTrue(call.kwargs["ephemeral"])
            self.assertIn(sheet["name"], call.args[0])
            self.assertIn(sheet["source_url"], call.args[0])
            card = call.kwargs["view"]
            if len(sheet["tool_ids"]) == 1 or form_for_worksheet(sheet["id"]):
                self.assertIsInstance(card, WorksheetCardView)
                buttons = {type(b) for b in card.children}
                if len(sheet["tool_ids"]) == 1:
                    self.assertIn(StartExerciseButton, buttons)
                else:
                    self.assertNotIn(StartExerciseButton, buttons)
                if form_for_worksheet(sheet["id"]):
                    self.assertIn(FillFormButton, buttons)
                else:
                    self.assertNotIn(FillFormButton, buttons)
            else:
                self.assertIsNone(card)
        view.stop()

    async def test_navigation_and_empty_results(self):
        sheets = find_worksheets()
        self.assertEqual(math.ceil(len(sheets) / PAGE_SIZE), 3)
        view = WorksheetView(1, sheets)
        self.assertTrue(view.previous.disabled)
        self.assertFalse(view.next.disabled)
        interaction = self._interaction()
        await view.next.callback(interaction)
        args = interaction.response.edit_message.call_args.kwargs
        self.assertEqual(args["view"].page, 2)
        self.assertIn("page 2/3", args["content"])
        self.assertIn("No matching worksheet", worksheet_page([], 1, "Worksheets"))
        for page in range(1, 4):
            self.assertLess(len(worksheet_page(sheets, page, "Worksheets")), 2000)

    async def test_only_original_user_can_navigate(self):
        view = WorksheetView(1, find_worksheets())
        stranger = self._interaction(user_id=2)
        self.assertFalse(await view.interaction_check(stranger))
        self.assertTrue(await view.interaction_check(self._interaction(user_id=1)))


class WorksheetCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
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

    async def test_search_opens_the_worksheet_browser(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("worksheet").callback(interaction, "urge")
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("Worksheets", call.args[0])
        self.assertIn("W06", call.args[0])
        self.assertIsInstance(call.kwargs["view"], WorksheetView)

    async def test_discipline_filter_and_page_bounds(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("worksheet").callback(interaction, "", "CBT")
        call = interaction.response.send_message.call_args
        self.assertIn("Worksheets · CBT", call.args[0])
        self.assertEqual(call.kwargs["view"].pages, 1)
        out_of_range = self._interaction()
        await self.bot.tree.get_command("worksheet").callback(out_of_range, "", "CBT", 5)
        self.assertIn("Choose a page from 1 to 1", out_of_range.response.send_message.call_args.args[0])

    async def test_no_match_offers_a_web_search(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("worksheet").callback(interaction, "nonexistent worksheet")
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("No worksheet in the saved library", call.args[0])
        self.assertIsInstance(call.kwargs["view"], WorksheetSearchView)

    async def test_web_search_button_uses_the_sourced_answer_path(self):
        view = WorksheetSearchView(100, "urge surfing")
        interaction = self._interaction()
        interaction.client = self.bot
        self.bot.answers = SimpleNamespace(answer=AsyncMock(return_value="Found a worksheet."))
        await view.search_web.callback(interaction)
        interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        self.assertTrue(interaction.followup.send.call_args.kwargs["ephemeral"])
        sent = self.bot.answers.answer.call_args.args[1]
        self.assertIn("urge surfing", sent)
        self.assertIn("worksheet", self.bot.answers.answer.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
