"""Offline tests for the Stock Picker page.

The page is built inside a gr.Blocks but never launched, so no server starts
and no network, AWS or LLM call can happen. Portal tests live in tests/.
"""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

from projects.stock_picker.ui import CSS, page
from projects.stock_picker.ui.inputs import INDUSTRIES
from projects.stock_picker.ui.workflow import STEPS

CLEAN_ENV = {
    k: v
    for k, v in os.environ.items()
    if k not in ("STOCK_PICKER_COMPANY_COUNT", "STOCK_PICKER_NEWS_DAYS")
}


def _build(hall_url=None):
    with (
        patch.dict(os.environ, CLEAN_ENV, clear=True),
        gr.Blocks(analytics_enabled=False) as blocks,
    ):
        parts = page.build_page(hall_url=hall_url)
    return blocks, parts


def _html_values(blocks):
    return " ".join(
        str(block.value)
        for block in blocks.blocks.values()
        if isinstance(block, gr.HTML)
    )


class BuildPageTest(unittest.TestCase):
    def test_form_defaults(self):
        _, parts = _build()
        self.assertEqual(parts["industry"].value, "Semiconductors")
        self.assertEqual(parts["company_count"].value, 1)
        self.assertEqual(parts["news_days"].value, 90)
        self.assertEqual(parts["risk"].value, "Moderate")
        self.assertEqual(parts["horizon"].value, "Medium")
        # No rounding in the browser: fractions reach prepare_inputs and are rejected.
        self.assertIsNone(parts["news_days"].precision)

    def test_industry_is_a_searchable_closed_list(self):
        _, parts = _build()
        industry = parts["industry"]
        self.assertEqual([value for _, value in industry.choices], list(INDUSTRIES))
        self.assertTrue(industry.filterable)
        self.assertFalse(industry.allow_custom_value)

    def test_company_count_offers_one_or_two(self):
        _, parts = _build()
        self.assertEqual([value for _, value in parts["company_count"].choices], [1, 2])

    def test_run_it_is_disabled_and_confirmation_starts_hidden(self):
        _, parts = _build()
        self.assertFalse(parts["run_it"].interactive)
        self.assertFalse(parts["confirm"].visible)
        self.assertFalse(parts["error"].visible)

    def test_run_it_has_no_event_handler(self):
        blocks, parts = _build()
        triggers = {
            target[0]
            for dependency in blocks.config["dependencies"]
            for target in dependency["targets"]
        }
        self.assertNotIn(parts["run_it"]._id, triggers)
        self.assertIn(parts["start"]._id, triggers)
        self.assertIn(parts["not_now"]._id, triggers)

    def test_header_brand(self):
        blocks, _ = _build()
        html = _html_values(blocks)
        self.assertIn("Wayhall", html)
        self.assertIn("by Mahantai", html)

    def test_standalone_page_has_no_exit_button(self):
        blocks, _ = _build()
        html = _html_values(blocks)
        self.assertNotIn("Exit to main hall", html)
        self.assertIn(page.LEAVE_TEXT_STANDALONE, html)

    def test_page_in_a_hall_shows_the_exit_button(self):
        blocks, _ = _build(hall_url="/")
        html = _html_values(blocks)
        self.assertIn('<a class="sp-exit" href="/">', html)
        self.assertIn(page.LEAVE_TEXT_WITH_HALL, html)

    def test_hall_address_is_escaped(self):
        self.assertIn(
            'href="/&quot;&gt;&lt;script&gt;"', page.header_html('/"><script>')
        )

    def test_workflow_shows_all_six_tasks(self):
        html = page.workflow_html(None)
        for step in STEPS:
            with self.subTest(step.task_name):
                self.assertIn(step.label, html)
        self.assertIn("At the same time", html)

    def test_workflow_matches_the_real_crew_tasks(self):
        from crewai.project.crew_loader import load_crew

        from projects.stock_picker.services.execution import REPOSITORY_ROOT

        crew, _ = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
        self.assertEqual(
            [step.task_name for step in STEPS], [task.name for task in crew.tasks]
        )


class ConfirmationHandlersTest(unittest.TestCase):
    def test_valid_inputs_show_confirmation(self):
        error, start, confirm = page.show_confirmation(
            "Semiconductors", 2, 90, "Moderate", "Medium"
        )
        self.assertFalse(error["visible"])
        self.assertFalse(start["visible"])
        self.assertTrue(confirm["visible"])

    def test_invalid_inputs_show_message_and_keep_start(self):
        error, start, confirm = page.show_confirmation(
            "Semiconductors", 1, 30.5, "Moderate", "Medium"
        )
        self.assertTrue(error["visible"])
        self.assertIn("whole number", error["value"])
        self.assertTrue(start["visible"])
        self.assertFalse(confirm["visible"])

    def test_unlisted_industry_is_rejected(self):
        error, _, confirm = page.show_confirmation(
            "Crypto", 1, 90, "Moderate", "Medium"
        )
        self.assertTrue(error["visible"])
        self.assertFalse(confirm["visible"])

    def test_checking_inputs_never_starts_research(self):
        with patch(
            "projects.stock_picker.services.execution.execute_stock_picker"
        ) as service:
            page.show_confirmation("Semiconductors", 1, 90, "Moderate", "Medium")
        service.assert_not_called()

    def test_not_now_hides_confirmation(self):
        error, start, confirm = page.hide_confirmation()
        self.assertFalse(error["visible"])
        self.assertTrue(start["visible"])
        self.assertFalse(confirm["visible"])


class RoomCssTest(unittest.TestCase):
    def test_css_is_scoped_to_the_room(self):
        for line in CSS.splitlines():
            if "{" not in line or line.lstrip().startswith(("@media", "/*")):
                continue
            for selector in line.split("{")[0].split(","):
                selector = selector.strip()
                if selector:
                    with self.subTest(selector):
                        self.assertTrue(
                            selector.startswith((".sp-room", "body:has(.sp-room)")),
                            selector,
                        )


if __name__ == "__main__":
    unittest.main()
