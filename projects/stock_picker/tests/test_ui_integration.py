"""The UI against the real service, offline.

Each case runs the real crew through the UI's run manager with the existing
Phase 3 fixture, which replaces only the Bedrock, web-search and STS
transports. The page code then reads the run folder the service really wrote.
"""

import os
import tempfile
import time
import unittest
from unittest.mock import patch

import phase3_native_fixtures as fixtures

from projects.stock_picker.services import execution
from projects.stock_picker.ui import views
from projects.stock_picker.ui.page import download_path
from projects.stock_picker.ui.progress import read_progress
from projects.stock_picker.ui.runs import RunManager

ALL_DONE = {
    "find_trending_companies": "done",
    "research_financials": "done",
    "analyze_market": "done",
    "evaluate_risks": "done",
    "rank_companies": "done",
    "generate_final_report": "done",
}


def run_through_ui(folder, env=None, **kwargs):
    """Start the fixture's service call through RunManager, as the page does."""
    manager = RunManager()  # the real execute_stock_picker
    order = []
    real_auth = execution.check_aws_authentication

    def through_manager(inputs):
        run = manager.start(inputs)
        while run.running:
            time.sleep(0.02)
        return run.result

    def on_auth():
        # Record whether the page already knew the run folder at sign-in time.
        order.append(("auth", manager.current.folder is not None))
        return real_auth()

    with (
        patch.dict(os.environ, env or {}),
        patch.object(fixtures, "execute_stock_picker", through_manager),
        patch.object(execution, "check_aws_authentication", on_auth),
    ):
        _, folder_written, calls, _, _ = fixtures.native_search_run(folder, **kwargs)
    return manager.current, folder_written, order, calls


class UiIntegrationTest(unittest.TestCase):
    def test_four_outcomes_from_the_real_service(self):
        cases = (
            ("report", {}, {"count": 2}),
            ("no_companies", {}, {"count": 0}),
            ("factual", {}, {"scenario": "narrative_failure"}),
            ("failed", {"STOCK_PICKER_MAX_LLM_CALLS": "7"}, {}),
        )
        for outcome, env, kwargs in cases:
            with (
                self.subTest(outcome),
                tempfile.TemporaryDirectory() as temporary,
            ):
                run, folder, order, calls = run_through_ui(temporary, env, **kwargs)
                self.assertEqual(run.outcome, outcome)
                # on_started gave the page the folder the service really used,
                # before the AWS sign-in check and so before any paid request.
                self.assertEqual(run.folder, folder)
                self.assertEqual(order, [("auth", True)])
                progress = read_progress(run.folder, run.started_at)
                statuses = views.stage_statuses(run, progress)
                self.assertTrue(progress.found)
                self.assertEqual(progress.model_calls, len(calls))
                html = views.result_html(run, statuses)
                board = views.board_html(statuses, progress)
                self.assertIn("Confirm ticker", board)
                if outcome == "report":
                    self.assertEqual(statuses, ALL_DONE)
                    self.assertIn("<h2>Summary</h2>", html)
                    self.assertIn("<h2>Scores</h2>", html)
                    self.assertIn("1. OFFLINE AAA Semiconductor (AAA)", html)
                    self.assertTrue(download_path(run).endswith(".md"))
                elif outcome == "no_companies":
                    self.assertEqual(
                        list(statuses.values()), ["done"] + ["skipped"] * 5
                    )
                    self.assertIn("We couldn't confirm this ticker", html)
                    self.assertTrue(download_path(run).endswith(".md"))
                elif outcome == "factual":
                    self.assertEqual(statuses["generate_final_report"], "factual")
                    self.assertIn("AI commentary is unavailable", html)
                    self.assertNotIn("<h2>Summary</h2>", html)
                    self.assertTrue(download_path(run).endswith(".md"))
                else:
                    self.assertEqual(run.failure, "budget")
                    self.assertIn("allowance of model calls", html)
                    self.assertIn("failed", statuses.values())
                    self.assertEqual(statuses["generate_final_report"], "skipped")
                    self.assertIsNone(download_path(run))
                    self.assertLessEqual(len(calls), 7)

    def test_on_started_is_optional_for_the_cli(self):
        import inspect

        parameter = inspect.signature(execution.execute_stock_picker).parameters[
            "on_started"
        ]
        self.assertIsNone(parameter.default)


if __name__ == "__main__":
    unittest.main()
