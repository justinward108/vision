import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from recovery_bot.pagination import FAQPages, faq_page


class FAQNavigation(unittest.IsolatedAsyncioTestCase):
    async def test_navigation_boundaries_and_duplicate_clicks(self):
        questions = [f"Question {n}" for n in range(25)]
        view = FAQPages(1, questions)
        self.assertTrue(view.previous.disabled)
        self.assertFalse(view.next.disabled)
        interaction = SimpleNamespace(response=SimpleNamespace(edit_message=AsyncMock()))
        for _ in range(2):
            await view.next.callback(interaction)
            args = interaction.response.edit_message.call_args.kwargs
            self.assertEqual(args["view"].page, 2)
            self.assertIn("page 2/3", args["content"])
        await args["view"].next.callback(interaction)
        last = interaction.response.edit_message.call_args.kwargs["view"]
        self.assertTrue(last.next.disabled)
        await last.previous.callback(interaction)
        self.assertEqual(interaction.response.edit_message.call_args.kwargs["view"].page, 2)

    async def test_only_original_user_can_navigate(self):
        view = FAQPages(1, [])
        interaction = SimpleNamespace(user=SimpleNamespace(id=2), response=SimpleNamespace(send_message=AsyncMock()))
        self.assertFalse(await view.interaction_check(interaction))
        self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])
        interaction.user.id = 1
        self.assertTrue(await view.interaction_check(interaction))
        self.assertTrue(view.previous.disabled)
        self.assertTrue(view.next.disabled)
        self.assertIn("No saved FAQ", faq_page([], 1))
