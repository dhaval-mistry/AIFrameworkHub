"""Offline tests for the run manager: one run at a time, never repeated.

Every test passes a fake service, so nothing here can reach AWS or a model.
"""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from pydantic import BaseModel, ValidationError

from projects.stock_picker.ui.runs import (
    FAILURE_NOTE,
    Run,
    RunInProgress,
    RunManager,
    describe_failure,
)
from shared.execution_budget import LLMBudgetExceeded
from shared.providers.aws.auth import AWSAuthenticationError


def _wait(manager):
    for _ in range(300):
        if not manager.current.running:
            return manager.current
        time.sleep(0.01)
    raise AssertionError("fake run did not finish")


class RunManagerTest(unittest.TestCase):
    def test_service_gets_the_inputs_and_an_on_started_callback(self):
        seen = {}

        def service(inputs, on_started=None):
            seen["inputs"] = inputs
            on_started(Path("run-folder"))
            seen["thread"] = threading.current_thread().name
            return SimpleNamespace(report_mode="ai_narrative")

        manager = RunManager(service)
        manager.start({"industry": "Semiconductors"})
        run = _wait(manager)
        self.assertEqual(seen["inputs"], {"industry": "Semiconductors"})
        # The service runs in a worker thread, so the page stays responsive.
        self.assertEqual(seen["thread"], "stock-picker-run")
        self.assertEqual(run.folder, Path("run-folder"))
        self.assertEqual(run.outcome, "report")

    def test_outcomes(self):
        for result, outcome in (
            (SimpleNamespace(report_mode="ai_narrative"), "report"),
            (SimpleNamespace(report_mode="factual_fallback"), "factual"),
            (SimpleNamespace(status="no_companies_found"), "no_companies"),
        ):
            with self.subTest(outcome):
                manager = RunManager(lambda inputs, on_started=None, r=result: r)
                manager.start({})
                self.assertEqual(_wait(manager).outcome, outcome)

    def test_a_second_start_while_working_is_refused(self):
        release, calls = threading.Event(), []

        def service(inputs, on_started=None):
            calls.append(inputs)
            release.wait(5)
            return SimpleNamespace(report_mode="ai_narrative")

        manager = RunManager(service)
        first = manager.start({"n": 1})
        with self.assertRaises(RunInProgress):
            manager.start({"n": 2})
        self.assertIs(manager.current, first)
        release.set()
        _wait(manager)
        self.assertEqual(calls, [{"n": 1}])

    def test_concurrent_starts_make_one_service_call(self):
        release, calls = threading.Event(), []

        def service(inputs, on_started=None):
            calls.append(inputs)
            release.wait(5)
            return SimpleNamespace(report_mode="ai_narrative")

        manager = RunManager(service)
        refused = []

        def press():
            try:
                manager.start({})
            except RunInProgress:
                refused.append(True)

        threads = [threading.Thread(target=press) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        release.set()
        _wait(manager)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(refused), 7)

    def test_a_failed_run_ends_and_is_never_retried(self):
        calls = []

        def service(inputs, on_started=None):
            calls.append(inputs)
            raise RuntimeError("provider detail that must stay private")

        manager = RunManager(service)
        manager.start({})
        run = _wait(manager)
        time.sleep(0.05)
        self.assertEqual(len(calls), 1)
        self.assertEqual(run.outcome, "failed")
        self.assertNotIn("private", run.failure_message)
        self.assertIn("RuntimeError", run.failure_message)
        # Only a new, explicit start runs again.
        manager.start({})
        _wait(manager)
        self.assertEqual(len(calls), 2)

    def test_no_result_counts_as_failed(self):
        manager = RunManager(lambda inputs, on_started=None: None)
        manager.start({})
        run = _wait(manager)
        self.assertEqual(run.outcome, "failed")
        self.assertTrue(run.failure_message)

    def test_budget_status_in_the_run_folder_wins_over_a_wrapped_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "execution_summary.json").write_text(
                json.dumps({"outcome": "budget_exhausted"}), encoding="utf-8"
            )

            def service(inputs, on_started=None):
                on_started(folder)
                raise RuntimeError("wrapped by the framework")

            manager = RunManager(service)
            manager.start({})
            self.assertEqual(_wait(manager).failure, "budget")

    def test_dismiss_hides_only_finished_runs(self):
        release = threading.Event()

        def service(inputs, on_started=None):
            release.wait(5)
            return SimpleNamespace(report_mode="ai_narrative")

        manager = RunManager(service)
        manager.start({})
        manager.dismiss()
        self.assertIsNotNone(manager.visible_run())  # still working
        release.set()
        _wait(manager)
        manager.dismiss()
        self.assertIsNone(manager.visible_run())

    def test_elapsed_time_stops_when_the_run_ends(self):
        run = Run(inputs={}, clock=10.0, finished=72.5)
        self.assertEqual(run.elapsed(), 62.5)


class DescribeFailureTest(unittest.TestCase):
    def test_budget(self):
        kind, message = describe_failure(LLMBudgetExceeded("limit 24"))
        self.assertEqual(kind, "budget")
        self.assertIn("allowance of model calls", message)

    def test_aws_sign_in_uses_the_safe_service_message(self):
        kind, message = describe_failure(AWSAuthenticationError("Run aws sso login."))
        self.assertEqual(kind, "auth")
        self.assertIn("Run aws sso login.", message)

    def test_validation_lists_fields_without_values(self):
        class Model(BaseModel):
            news_days: int

        try:
            Model.model_validate({"news_days": "SECRET-VALUE"})
        except ValidationError as error:
            kind, message = describe_failure(error)
        self.assertEqual(kind, "invalid")
        self.assertIn("news_days", message)
        self.assertNotIn("SECRET-VALUE", message)

    def test_other_errors_show_only_the_type(self):
        kind, message = describe_failure(KeyError("internal path C:/secret"))
        self.assertEqual(kind, "error")
        self.assertNotIn("secret", message)

    def test_failure_note_warns_about_paid_retries(self):
        self.assertIn("new paid calls", FAILURE_NOTE)


if __name__ == "__main__":
    unittest.main()
