"""Local artifact tests use synthetic approved data; no providers or agents."""

import json
import os
import tempfile
import unittest
from contextvars import copy_context
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from contract_fixtures import migrate
from crewai.tasks.task_output import TaskOutput
from fixture_builders import create_company, create_result
from test_execution import report_for

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.guardrails.company_discovery import (
    company_discovery_guardrail,
)
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    publish_task_result,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.artifacts import (
    ArtifactPersistenceError,
    RunArtifacts,
    archive_run,
    execution_artifacts,
)
from shared.settings import WebSearchSettings

INPUTS = {
    "industry": "Technology",
    "current_date": "2026-12-07",
    "company_count": 2,
    "news_days": 30,
    "risk_tolerance": "Moderate",
    "investment_horizon": "Long",
}


class TestArtifacts(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.settings = StockPickerSettings(output_dir=self.root, save_outputs=True)
        self.crew = SimpleNamespace(tasks=[], usage_metrics=None)
        self.enterContext(research_execution_scope())
        initialize_research_context(INPUTS)

    def test_unique_directories_never_replace_previous_run(self):
        first = RunArtifacts(self.root, {}, INPUTS)
        first.write_json("sentinel.json", {"keep": True})
        second = RunArtifacts(self.root, {}, INPUTS)
        self.assertNotEqual(first.path, second.path)
        self.assertEqual(
            json.loads((first.path / "sentinel.json").read_text()), {"keep": True}
        )

    def discovery_output(self):
        contract = migrate("discovery", create_result([create_company()]))
        return TaskOutput(
            description="Synthetic discovery",
            agent="finder",
            raw=contract.model_dump_json(),
        )

    def test_guardrail_validation_never_saves_publication_does(self):
        with execution_artifacts(
            self.crew, self.settings, WebSearchSettings(), INPUTS
        ) as store:
            invalid = TaskOutput(
                description="Synthetic discovery", agent="finder", raw="Not JSON"
            )
            self.assertFalse(company_discovery_guardrail(invalid)[0])
            passed, output = copy_context().run(
                company_discovery_guardrail, self.discovery_output()
            )
            self.assertTrue(passed, output)
            # Passing the guardrail is not task completion: nothing is approved
            # or written until the native task publishes its result.
            self.assertFalse((store.path / "01_discovery.json").exists())
            with self.assertRaises(RuntimeError):
                get_validated_result("find_trending_companies")
            publish_task_result("find_trending_companies", output.pydantic)
            self.assertEqual(
                get_validated_result("find_trending_companies").companies[0].ticker,
                "AAA",
            )
            saved = json.loads((store.path / "01_discovery.json").read_text())
            self.assertEqual(saved["companies"][0]["D02"]["value"], "AAA")

    def test_partial_failure_retains_approved_outputs_and_marks_missing_report(self):
        with (
            self.assertRaisesRegex(RuntimeError, "Synthetic later failure"),
            execution_artifacts(
                self.crew, self.settings, WebSearchSettings(), INPUTS
            ) as store,
        ):
            save_validated_result(
                "find_trending_companies", create_result([create_company()])
            )
            raise RuntimeError("Synthetic later failure")
        summary = json.loads((store.path / "execution_summary.json").read_text())
        self.assertEqual(summary["outcome"], "failed")
        self.assertTrue((store.path / "01_discovery.json").exists())
        self.assertFalse(summary["final_report_available"])
        self.assertFalse((store.path / "06_final_report.json").exists())

    def test_disabled_storage_creates_no_run_directory(self):
        settings = StockPickerSettings(
            output_dir=self.root / "disabled", save_outputs=False
        )
        with execution_artifacts(
            self.crew, settings, WebSearchSettings(), INPUTS
        ) as store:
            save_validated_result(
                "find_trending_companies", create_result([create_company()])
            )
            self.assertIsNone(store)
        self.assertFalse(settings.output_dir.exists())

    def test_final_markdown_archive_sanitization_and_invalidation_history(self):
        with patch.dict(
            os.environ, {"SYNTHETIC_SECRET_TOKEN": "sensitive-synthetic-value"}
        ):
            with execution_artifacts(
                self.crew, self.settings, WebSearchSettings(), INPUTS
            ) as store:
                report = report_for(INPUTS)
                report.executive_summary = "sensitive-synthetic-value"
                save_validated_result("generate_final_report", report)
                self.assertTrue((store.path / "06_final_report.md").exists())
                # A later upstream replacement must not leave a stale approved report.
                save_validated_result(
                    "find_trending_companies", create_result([create_company()])
                )
                self.assertFalse((store.path / "06_final_report.json").exists())
                self.assertFalse((store.path / "06_final_report.md").exists())
                self.assertTrue(list((store.path / "history").glob("*.json")))
            archive = archive_run(store.path)
            with ZipFile(archive) as bundle:
                manifest = json.loads(bundle.read("MANIFEST.json"))
                self.assertIn("06_final_report.json", manifest["unavailable"])
                self.assertTrue(
                    all(
                        b" sensitive-synthetic-value" not in bundle.read(name)
                        and b"sensitive-synthetic-value" not in bundle.read(name)
                        for name in bundle.namelist()
                    )
                )

    def test_storage_failure_does_not_turn_guardrail_pass_into_retry(self):
        task = SimpleNamespace(
            name="find_trending_companies",
            callback=None,
            start_time=None,
            end_time=None,
            retry_count=0,
            output=None,
        )
        self.crew.tasks = [task]
        with (
            self.assertRaises(ArtifactPersistenceError),
            execution_artifacts(
                self.crew, self.settings, WebSearchSettings(), INPUTS
            ) as store,
        ):
            passed, output = company_discovery_guardrail(self.discovery_output())
            self.assertTrue(passed, output)
            # A write failure is recorded, not raised inside the worker, so it
            # can never trigger a paid guardrail retry.
            with patch.object(
                store, "write_json", side_effect=OSError("Synthetic disk failure")
            ):
                publish_task_result("find_trending_companies", output.pydantic)
            # The native task-boundary callback stops before the next task.
            task.callback(output)
        self.assertIsNone(task.callback)
        summary = json.loads((store.path / "execution_summary.json").read_text())
        self.assertEqual(summary["outcome"], "failed")
        self.assertTrue(summary["persistence_errors"])
