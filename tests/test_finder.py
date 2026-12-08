import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from recovery_bot.app import RecoveryBot
from recovery_bot.catalog import (
    PROBLEMS, PROBLEMS_BY_ID, TOOLS, match_problems, tools_for_problem,
)
from recovery_bot.config import Settings
from recovery_bot.library import LibraryView, ProblemPickerView, ProblemSelect
from recovery_bot.policy import EMERGENCY_MESSAGE


class ProblemDataTests(unittest.TestCase):
    def test_problems_are_complete_and_cover_every_tool(self):
        ids = [problem["id"] for problem in PROBLEMS]
        self.assertEqual(len(ids), len(set(ids)))
        for problem in PROBLEMS:
            self.assertTrue(problem["name"])
            self.assertTrue(problem["description"].strip())
            self.assertTrue(problem["keywords"])
            self.assertTrue(all(keyword.strip() for keyword in problem["keywords"]))
            tools = tools_for_problem(problem["id"])
            self.assertGreaterEqual(len(tools), 2, problem["id"])
        for tool in TOOLS:
            problems = tool.get("problems", [])
            self.assertGreaterEqual(len(problems), 1, tool["id"])
            self.assertLessEqual(len(problems), 4, tool["id"])
            self.assertEqual(set(problems) - set(PROBLEMS_BY_ID), set(), tool["id"])

    def test_matching_prefers_exact_problems_then_keywords(self):
        self.assertEqual(match_problems("anxiety")[0][0]["id"], "anxiety")
        self.assertEqual(match_problems("cravings")[0][0]["id"], "urges")
        self.assertEqual(match_problems("self-esteem")[0][0]["id"], "self-esteem")
        self.assertEqual(match_problems("I have a craving")[0][0]["id"], "urges")
        self.assertEqual(match_problems("I keep thinking about using")[0][0]["id"], "urges")
        self.assertEqual(match_problems("I feel worthless")[0][0]["id"], "self-esteem")
        self.assertEqual(match_problems("I can't sleep")[0][0]["id"], "sleep")
        self.assertEqual(match_problems("my partner and I keep arguing")[0][0]["id"], "relationships")
        self.assertEqual(match_problems("urge surfing")[0][0]["id"], "urges")
        self.assertIn("T15", [t["id"] for t in tools_for_problem("urges")])

    def test_word_boundaries_and_unknown_text(self):
        self.assertEqual(match_problems("made a mistake"), [])
        self.assertEqual(match_problems("something random xyz"), [])
        self.assertEqual(match_problems(""), [])
        stressed = match_problems("I feel stressed and anxious")
        self.assertEqual([p["id"] for p, _ in stressed], ["anxiety", "stress"])


class ProblemPickerTests(unittest.IsolatedAsyncioTestCase):
    def _interaction(self, user_id=1):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            response=SimpleNamespace(send_message=AsyncMock(), edit_message=AsyncMock()),
        )

    async def test_select_lists_every_problem_and_opens_its_browser(self):
        select = ProblemSelect()
        self.assertEqual(len(select.options), len(PROBLEMS))
        select._values = ["urges"]
        interaction = self._interaction()
        await select.callback(interaction)
        call = interaction.response.edit_message.call_args
        self.assertIn("Urges and cravings", call.kwargs["content"])
        self.assertIn("T15", call.kwargs["content"])
        self.assertIsInstance(call.kwargs["view"], LibraryView)
        self.assertEqual(call.kwargs["view"].tools[0]["id"], "T09")

    async def test_only_original_user_can_pick(self):
        view = ProblemPickerView(1)
        stranger = self._interaction(user_id=2)
        self.assertFalse(await view.interaction_check(stranger))
        self.assertTrue(await view.interaction_check(self._interaction(user_id=1)))


class FindCommandTests(unittest.IsolatedAsyncioTestCase):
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

    async def test_known_problem_opens_its_library_browser(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("find").callback(interaction, "I have a craving")
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("Urges and cravings", call.args[0])
        self.assertIn("T15", call.args[0])
        self.assertLess(len(call.args[0]), 2000)
        self.assertIsInstance(call.kwargs["view"], LibraryView)

    async def test_mixed_description_names_related_problems(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("find").callback(interaction, "I feel stressed and anxious")
        content = interaction.response.send_message.call_args.args[0]
        self.assertIn("Anxiety and worry", content)
        self.assertIn("Also related: Stress and overwhelm", content)

    async def test_unmatched_description_opens_the_problem_picker(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("find").callback(interaction, "something random xyz")
        call = interaction.response.send_message.call_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("could not match", call.args[0])
        self.assertIn('"something random xyz"', call.args[0])
        self.assertIsInstance(call.kwargs["view"], ProblemPickerView)

    async def test_crisis_language_gets_the_safety_message(self):
        interaction = self._interaction()
        await self.bot.tree.get_command("find").callback(interaction, "I want to kill myself")
        call = interaction.response.send_message.call_args
        self.assertEqual(call.args[0], EMERGENCY_MESSAGE)
        self.assertNotIn("view", call.kwargs)

    async def test_find_command_takes_a_problem_argument(self):
        command = self.bot.tree.get_command("find")
        self.assertEqual([p.name for p in command.parameters], ["problem"])


if __name__ == "__main__":
    unittest.main()
