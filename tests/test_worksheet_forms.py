import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord

from recovery_bot.app import RecoveryBot
from recovery_bot.catalog import (
    WORKSHEETS, WORKSHEETS_BY_ID, WORKSHEET_FORMS,
    form_for_worksheet,
)
from recovery_bot.config import Settings
from recovery_bot.exercises import ExerciseView
from recovery_bot.forms import (
    FormAnswerModal, FormResumeView, WorksheetFormView,
    form_recap_chunks, form_text,
)
from recovery_bot.library import (
    FillFormButton, StartExerciseButton, WorksheetCardView,
    WorksheetSelect, WorksheetView, worksheet_page,
)


class WorksheetFormDataTests(unittest.TestCase):
    def test_forms_are_complete_and_link_to_real_worksheets(self):
        ids = [form["id"] for form in WORKSHEET_FORMS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(WORKSHEET_FORMS), 36)
        for form in WORKSHEET_FORMS:
            self.assertIn(form["worksheet_id"], WORKSHEETS_BY_ID)
            self.assertIs(form_for_worksheet(form["worksheet_id"]), form)
            self.assertTrue(form["intro"].strip())
            self.assertTrue(3 <= len(form["questions"]) <= 5)
            for question in form["questions"]:
                self.assertTrue(question["prompt"].strip())
                self.assertIn(question.get("style", "paragraph"), {"short", "paragraph"})
                self.assertLessEqual(len(question.get("placeholder", "")), 100)
            self.assertLess(len(form_text(form, -1)), 2000)
            for step in range(len(form["questions"]) + 1):
                self.assertLess(len(form_text(form, step, {0: "x" * 1000})), 2000)
        self.assertEqual(
            {form["worksheet_id"] for form in WORKSHEET_FORMS},
            {sheet["id"] for sheet in WORKSHEETS},
        )

    def test_recap_chunks_split_long_answers(self):
        form = next(f for f in WORKSHEET_FORMS if f["id"] == "F01")
        answers = {0: "a" * 1000, 1: "b" * 1000, 2: "c" * 1000, 3: "d" * 1000}
        chunks = form_recap_chunks(form, answers)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 2000 for chunk in chunks))
        joined = "\n\n".join(chunks)
        self.assertIn("Cost Benefit Analysis", joined)
        self.assertIn("a" * 1000, joined)


class WorksheetFormViewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.form = next(f for f in WORKSHEET_FORMS if f["id"] == "F01")

    async def test_typed_answers_are_shown_back_and_carried_between_questions(self):
        view = WorksheetFormView(100, self.form, 0)
        interaction = AsyncMock()
        await view.answer.callback(interaction)
        modal = interaction.response.send_modal.call_args.args[0]
        self.assertIsInstance(modal, FormAnswerModal)
        modal.answer._value = "More time with my kids"
        submit = AsyncMock()
        await modal.on_submit(submit)
        kwargs = submit.response.edit_message.call_args.kwargs
        self.assertIn("More time with my kids", kwargs["content"])
        self.assertIn("Your answer", kwargs["content"])
        shown = kwargs["view"]
        self.assertEqual(shown.answers, {0: "More time with my kids"})
        self.assertEqual(shown.advance.label, "Next")
        self.assertEqual(shown.answer.label, "Edit answer")
        self.assertEqual(view.answers, {})  # The earlier view is not mutated.

    async def test_advance_and_back_do_not_mutate_steps(self):
        view = WorksheetFormView(100, self.form, 0)
        interaction = AsyncMock()
        interaction.user.id = 100
        self.assertTrue(await view.interaction_check(interaction))
        interaction.user.id = 200
        self.assertFalse(await view.interaction_check(interaction))
        interaction.user.id = 100
        await view.move(interaction, 1)
        await view.move(interaction, 1)
        self.assertEqual(view.step, 0)
        self.assertEqual(interaction.response.edit_message.call_args.kwargs["view"].step, 1)

    async def test_finishing_sends_a_recap_and_enables_the_copy_button(self):
        answers = {0: "a1", 1: "a2", 2: "a3"}
        view = WorksheetFormView(100, self.form, 3, answers)
        interaction = AsyncMock()
        await view.advance.callback(interaction)
        kwargs = interaction.response.edit_message.call_args.kwargs
        end = kwargs["view"]
        self.assertEqual(end.step, 4)
        self.assertIn("reached the end", kwargs["content"])
        self.assertFalse(end.send_copy.disabled)
        self.assertTrue(end.answer.disabled)
        self.assertTrue(interaction.followup.send.called)
        sent = "\n".join(call.args[0] for call in interaction.followup.send.call_args_list)
        self.assertIn("a1", sent)
        self.assertIn("a3", sent)

    async def test_copy_button_sends_a_dm_and_reports_closed_dms(self):
        answers = {0: "a1", 1: "a2", 2: "a3", 3: "a4"}
        end = WorksheetFormView(100, self.form, 4, answers)
        interaction = AsyncMock()
        await end.send_copy.callback(interaction)
        self.assertEqual(interaction.user.send.await_count, 1)
        interaction.response.send_message.assert_awaited_once_with("Sent — check your DMs.", ephemeral=True)

        blocked = AsyncMock()
        blocked.user.send = AsyncMock(
            side_effect=discord.Forbidden(Mock(status=403), "Forbidden"))
        await end.send_copy.callback(blocked)
        message = blocked.response.send_message.call_args.args[0]
        self.assertIn("couldn't send you a DM", message)

    async def test_pause_resume_and_stop(self):
        view = WorksheetFormView(100, self.form, 1, {0: "a1"})
        interaction = AsyncMock()
        await view.pause.callback(interaction)
        resume = interaction.response.edit_message.call_args.kwargs["view"]
        self.assertIsInstance(resume, FormResumeView)
        resumed = AsyncMock()
        await resume.resume.callback(resumed)
        back = resumed.response.edit_message.call_args.kwargs["view"]
        self.assertIsInstance(back, WorksheetFormView)
        self.assertEqual(back.step, 1)
        self.assertEqual(back.answers, {0: "a1"})

        stopping = AsyncMock()
        await back.stop_form.callback(stopping)
        content = stopping.response.edit_message.call_args.kwargs["content"]
        self.assertIn("Worksheet stopped.", content)
        self.assertIn("a1", content)

        empty = WorksheetFormView(100, self.form, 0)
        stopping_empty = AsyncMock()
        await empty.stop_form.callback(stopping_empty)
        self.assertEqual(
            stopping_empty.response.edit_message.call_args.kwargs["content"], "Worksheet stopped.")

    async def test_my_answers_shows_the_full_recap(self):
        view = WorksheetFormView(100, self.form, 2, {0: "first", 1: "second"})
        interaction = AsyncMock()
        await view.show_answers.callback(interaction)
        first = interaction.response.send_message.call_args.args[0]
        self.assertIn("first", first)
        self.assertIn("second", first)


class WorksheetCardViewTests(unittest.IsolatedAsyncioTestCase):
    def test_card_buttons_depend_on_form_and_related_tools(self):
        both = WorksheetCardView(1, WORKSHEETS_BY_ID["W01"])  # Form + one tool.
        self.assertEqual([type(b) for b in both.children], [FillFormButton, StartExerciseButton])
        form_only = WorksheetCardView(1, WORKSHEETS_BY_ID["W04"])  # Form + two tools.
        self.assertEqual([type(b) for b in form_only.children], [FillFormButton])
        no_tools = WorksheetCardView(1, WORKSHEETS_BY_ID["W31"])  # Form, no tools.
        self.assertEqual([type(b) for b in no_tools.children], [FillFormButton])

    async def test_fill_button_starts_the_form_and_exercise_button_starts_the_exercise(self):
        view = WorksheetCardView(1, WORKSHEETS_BY_ID["W01"])
        fill, start = view.children
        interaction = AsyncMock()
        interaction.user.id = 1
        await fill.callback(interaction)
        call = interaction.response.send_message.call_args
        self.assertIn("Cost Benefit Analysis", call.args[0])
        self.assertIsInstance(call.kwargs["view"], WorksheetFormView)

        exercise = AsyncMock()
        exercise.user.id = 1
        await start.callback(exercise)
        call = exercise.response.send_message.call_args
        self.assertIsInstance(call.kwargs["view"], ExerciseView)

    async def test_select_attaches_the_card_view(self):
        select = WorksheetSelect([WORKSHEETS_BY_ID["W31"]])
        select._values = ["W31"]
        interaction = AsyncMock()
        await select.callback(interaction)
        view = interaction.response.send_message.call_args.kwargs["view"]
        self.assertIsInstance(view, WorksheetCardView)
        self.assertEqual([type(b) for b in view.children], [FillFormButton])
        select = WorksheetSelect([WORKSHEETS_BY_ID["W01"]])
        select._values = ["W01"]
        await select.callback(interaction)
        self.assertIsInstance(interaction.response.send_message.call_args.kwargs["view"], WorksheetCardView)

    def test_worksheet_pages_mark_interactive_worksheets(self):
        first_page = worksheet_page(WORKSHEETS, 1, "Worksheets")
        self.assertIn("**W01** Cost Benefit Analysis (SMART) ✎", first_page)
        last_page = worksheet_page(WORKSHEETS, 3, "Worksheets")
        self.assertIn("**W31** The Twelve Steps (12-step) ✎", last_page)
        self.assertIn("✎ marks worksheets you can fill out here in Discord.", last_page)


class FillCommandTests(unittest.IsolatedAsyncioTestCase):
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

    async def test_fill_by_id_and_by_name(self):
        for query in ("W01", "Cost Benefit Analysis"):
            interaction = self._interaction()
            await self.bot.tree.get_command("fill").callback(interaction, query)
            call = interaction.response.send_message.call_args
            self.assertTrue(call.kwargs["ephemeral"])
            self.assertIn("Cost Benefit Analysis", call.args[0])
            self.assertIsInstance(call.kwargs["view"], WorksheetFormView)

    async def test_fill_without_a_match(self):
        unknown = self._interaction()
        await self.bot.tree.get_command("fill").callback(unknown, "nonexistent worksheet")
        self.assertIn("Choose a worksheet from autocomplete",
                      unknown.response.send_message.call_args.args[0])

    async def test_form_autocomplete_lists_only_interactive_worksheets(self):
        command = self.bot.tree.get_command("fill")
        handler = command._params["worksheet"].autocomplete
        interaction = AsyncMock()
        choices = await handler(interaction, "cost")
        self.assertEqual([(c.name, c.value) for c in choices],
                         [("W01 · Cost Benefit Analysis", "W01")])
        sleep = await handler(interaction, "sleep")
        self.assertEqual([(c.name, c.value) for c in sleep],
                         [("W32 · Sleep Workbook", "W32")])
        # Discord caps autocomplete at 25, so an empty query returns the first 25.
        all_choices = await handler(interaction, "")
        self.assertEqual(len(all_choices), 25)


if __name__ == "__main__":
    unittest.main()
