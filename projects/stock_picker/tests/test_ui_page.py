"""Offline tests for the Stock Picker page.

The page is built inside a gr.Blocks but never launched, so no server starts
and no network, AWS or LLM call can happen. Portal tests live in tests/.
"""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

from projects.stock_picker.ui import CSS, page
from projects.stock_picker.ui.inputs import INDUSTRIES
from projects.stock_picker.ui.runs import Run, RunManager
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

    def test_confirmation_and_run_view_start_hidden(self):
        _, parts = _build()
        self.assertFalse(parts["confirm"].visible)
        self.assertFalse(parts["error"].visible)
        self.assertFalse(parts["run_view"].visible)
        self.assertFalse(parts["timer"].active)

    def test_run_it_is_wired_only_inside_the_confirmation(self):
        blocks, parts = _build()
        triggers = {
            target[0]
            for dependency in blocks.config["dependencies"]
            for target in dependency["targets"]
        }
        for name in ("start", "not_now", "run_it", "new_research"):
            with self.subTest(name):
                self.assertIn(parts[name]._id, triggers)
        # Run it is reachable only through the paid-run notice.
        self.assertIs(parts["run_it"].parent.parent, parts["confirm"])

    def test_workflow_and_commentary_are_separate_accordions(self):
        _, parts = _build()
        sections = (parts["workflow_section"], parts["commentary_section"])
        for section in sections:
            self.assertIsInstance(section, gr.Accordion)
            self.assertTrue(section.open)
        self.assertEqual(
            [section.label for section in sections],
            [page.WORKFLOW_LABEL, page.COMMENTARY_LABEL],
        )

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
        error, start, confirm, summary = page.show_confirmation(
            "Semiconductors", 2, 90, "Moderate", "Medium"
        )
        self.assertFalse(error["visible"])
        self.assertFalse(start["visible"])
        self.assertTrue(confirm["visible"])
        # The notice repeats exactly what will be run.
        self.assertEqual(
            summary["value"],
            "Semiconductors · 2 companies · news from the last 90 days · "
            "Moderate risk · Medium horizon",
        )

    def test_invalid_inputs_show_message_and_keep_start(self):
        error, start, confirm, _ = page.show_confirmation(
            "Semiconductors", 1, 30.5, "Moderate", "Medium"
        )
        self.assertTrue(error["visible"])
        self.assertIn("whole number", error["value"])
        self.assertTrue(start["visible"])
        self.assertFalse(confirm["visible"])

    def test_unlisted_industry_is_rejected(self):
        error, _, confirm, _ = page.show_confirmation(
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


# Positions in the tuple every view handler returns (see page.render).
TITLE, SETUP, RUN_VIEW, STRIP, WORKFLOW, BOARD, COMMENTARY, FEED = range(8)
RESULTS, DOWNLOAD, NEW, LEAVE, TIMER = range(8, 13)
VALID = ("Semiconductors", 2, 90, "Moderate", "Medium")


class FakeService:
    """Stands in for execute_stock_picker: records calls, waits to be released."""

    def __init__(self, result=None, error=None, folder=None):
        self.calls, self.result, self.error, self.folder = [], result, error, folder
        self.release = threading.Event()

    def __call__(self, inputs, on_started=None):
        self.calls.append(inputs)
        if self.folder is not None:
            on_started(self.folder)
        self.release.wait(5)
        if self.error is not None:
            raise self.error
        return self.result


def _build_with(service, hall_url="/"):
    manager = RunManager(service)
    with (
        patch.dict(os.environ, CLEAN_ENV, clear=True),
        gr.Blocks(analytics_enabled=False),
    ):
        parts = page.build_page(hall_url=hall_url, manager=manager)
    return manager, parts["handlers"]


def _wait(manager):
    for _ in range(200):
        if not manager.current.running:
            return
        time.sleep(0.01)
    raise AssertionError("fake run did not finish")


class RunFlowTest(unittest.TestCase):
    def test_load_without_a_run_shows_the_form(self):
        _, handlers = _build_with(FakeService())
        view = handlers["load"]()
        self.assertTrue(view[SETUP]["visible"])
        self.assertFalse(view[RUN_VIEW]["visible"])
        self.assertFalse(view[TIMER].active)

    def test_run_it_starts_one_run_and_shows_progress(self):
        service = FakeService(result=SimpleNamespace(report_mode="ai_narrative"))
        manager, handlers = _build_with(service)
        view = handlers["run"](*VALID)
        self.assertEqual(len(service.calls), 1)
        self.assertEqual(
            service.calls[0],
            {
                "industry": "Semiconductors",
                "company_count": 2,
                "news_days": 90,
                "risk_tolerance": "Moderate",
                "investment_horizon": "Medium",
            },
        )
        self.assertFalse(view[2]["visible"])  # confirmation closed
        self.assertTrue(view[3 + RUN_VIEW]["visible"])
        self.assertTrue(view[3 + TIMER].active)
        self.assertIn("Researching now", view[3 + TITLE])
        service.release.set()
        _wait(manager)

    def test_invalid_inputs_never_reach_the_service(self):
        service = FakeService()
        _, handlers = _build_with(service)
        for values in (
            ("Semiconductors", 2, 30.5, "Moderate", "Medium"),
            ("Crypto", 1, 90, "Moderate", "Medium"),
            ("Semiconductors", 3, 90, "Moderate", "Medium"),
            ("Semiconductors", 1, 90, "Reckless", "Medium"),
        ):
            with self.subTest(values):
                view = handlers["run"](*values)
                self.assertTrue(view[0]["visible"])  # the error message
        self.assertEqual(service.calls, [])

    def test_second_start_while_running_is_refused(self):
        service = FakeService(result=SimpleNamespace(report_mode="ai_narrative"))
        manager, handlers = _build_with(service)
        handlers["run"](*VALID)
        first = manager.current
        view = handlers["run"]("Banking", 1, 30, "Low", "Short")
        self.assertEqual(len(service.calls), 1)
        self.assertIs(manager.current, first)
        self.assertIn("Semiconductors", view[3 + STRIP])
        service.release.set()
        _wait(manager)

    def test_reload_and_ticks_show_the_same_run_without_starting_another(self):
        service = FakeService(result=SimpleNamespace(report_mode="ai_narrative"))
        manager, handlers = _build_with(service)
        handlers["run"](*VALID)
        for handler in ("load", "tick", "load"):
            view = handlers[handler]()
            self.assertTrue(view[RUN_VIEW]["visible"])
            self.assertTrue(view[TIMER].active)
        self.assertEqual(len(service.calls), 1)
        service.release.set()
        _wait(manager)

    def test_finished_run_stops_the_timer_and_closes_the_sections(self):
        service = FakeService(error=RuntimeError("provider said <secret>"))
        manager, handlers = _build_with(service)
        handlers["run"](*VALID)
        service.release.set()
        _wait(manager)
        view = handlers["tick"]()
        self.assertFalse(view[TIMER].active)
        self.assertFalse(view[WORKFLOW]["open"])
        self.assertFalse(view[COMMENTARY]["open"])
        self.assertIn("Stopped early", view[TITLE])
        self.assertTrue(view[RESULTS]["visible"])
        self.assertNotIn("secret", view[RESULTS]["value"])
        self.assertEqual(view[NEW]["value"], "Change the inputs")
        self.assertFalse(view[DOWNLOAD]["visible"])

    def test_failed_run_is_not_restarted_by_loading_or_ticking(self):
        service = FakeService(error=RuntimeError("boom"))
        service.release.set()
        manager, handlers = _build_with(service)
        handlers["run"](*VALID)
        _wait(manager)
        for _ in range(3):
            handlers["load"]()
            handlers["tick"]()
        self.assertEqual(len(service.calls), 1)

    def test_new_research_returns_to_the_form_and_allows_a_new_run(self):
        service = FakeService(error=RuntimeError("ended"))
        service.release.set()
        manager, handlers = _build_with(service)
        handlers["run"](*VALID)
        _wait(manager)
        view = handlers["new"]()
        self.assertTrue(view[SETUP]["visible"])
        self.assertFalse(view[RUN_VIEW]["visible"])
        # Reloading after "New research" keeps the form.
        self.assertTrue(handlers["load"]()[SETUP]["visible"])
        handlers["run"](*VALID)
        _wait(manager)
        self.assertEqual(len(service.calls), 2)

    def test_download_offers_a_copy_of_the_saved_markdown(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "20261222T000000000000Z_abcdef123456"
            folder.mkdir()
            (folder / "06_final_report.md").write_text("# Report\n", encoding="utf-8")
            service = FakeService(
                result=SimpleNamespace(report_mode="ai_narrative"), folder=folder
            )
            service.release.set()
            manager, _ = _build_with(service)
            manager.start(dict(zip(("industry",), VALID)))
            _wait(manager)
            path = Path(page.download_path(manager.current))
            self.assertNotEqual(path.parent, folder)
            self.assertEqual(path.read_text(encoding="utf-8"), "# Report\n")

    def test_no_download_for_a_failed_run(self):
        run = Run(inputs={}, folder=Path("unused"), finished=0.0, failure="error")
        self.assertIsNone(page.download_path(run))


class RoomCssTest(unittest.TestCase):
    def test_css_is_scoped_to_the_room(self):
        for line in CSS.splitlines():
            # Media queries hold scoped rules; the animation name is sp- prefixed.
            if "{" not in line or line.lstrip().startswith(
                ("@media", "/*", "@keyframes sp-")
            ):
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
