import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from recovery_bot.app import RecoveryBot
from recovery_bot.config import Settings


class ProgramCommands(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bot = RecoveryBot(Settings(discord_token="test", state_path=Path(self.temp.name) / "usage.db"))
        self.addAsyncCleanup(self.bot.close)
        self.interaction = SimpleNamespace(response=SimpleNamespace(send_message=AsyncMock()))

    async def test_direct_resources_are_private_and_do_not_research(self):
        for command, program, url in [
            ("steps", "SLAA", "The_Twelve_Steps_of_SLAA.pdf"),
            ("traditions", "Al-Anon", "the-twelve-traditions"),
            ("just-for-today", "NA", "na.org/daily-meditations/"),
            ("just-for-today", "AA", "aa.org/daily-reflections"),
            ("just-for-today", "ACA", "adultchildren.org/literature/meditation/"),
        ]:
            with patch("recovery_bot.app.send_answer", new_callable=AsyncMock) as lookup:
                await self.bot.tree.get_command(command).callback(self.interaction, program)
                lookup.assert_not_awaited()
            call = self.interaction.response.send_message.call_args
            self.assertIn(url, call.args[0])
            self.assertTrue(call.kwargs["ephemeral"])

    async def test_missing_daily_reading_researches_only_selected_program(self):
        with patch("recovery_bot.app.send_answer", new_callable=AsyncMock) as lookup:
            await self.bot.tree.get_command("just-for-today").callback(self.interaction, "SLAA")
            lookup.assert_awaited_once()
            self.assertIn("Sex and Love Addicts Anonymous", lookup.call_args.args[2])
            self.assertIn("if none can be verified", lookup.call_args.args[2])

    async def test_non_twelve_step_and_unknown_names_do_not_invent_literature(self):
        with patch("recovery_bot.app.send_answer", new_callable=AsyncMock) as lookup:
            for program in ["Women for Sobriety", "made-up-program"]:
                await self.bot.tree.get_command("steps").callback(self.interaction, program)
                self.assertTrue(self.interaction.response.send_message.call_args.kwargs["ephemeral"])
            lookup.assert_not_awaited()

    async def test_faq_pages_fit_discord_and_invalid_page_is_private(self):
        command = self.bot.tree.get_command("faq")
        for page in [1, 2, 3, 999]:
            await command.callback(self.interaction, page=page)
            call = self.interaction.response.send_message.call_args
            self.assertLessEqual(len(call.args[0]), 2000)
            self.assertTrue(call.kwargs["ephemeral"])
