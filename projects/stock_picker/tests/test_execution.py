"""Offline service tests; only the final test uses native synchronous kickoff."""

import os
import tempfile
import unittest
from contextlib import nullcontext, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from crewai import Agent, Crew, Task
from pydantic import BaseModel, ValidationError
from test_research_search import seed_search_scope

from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    initialize_research_context,
    publish_task_result,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.execution import execute_stock_picker
from shared.dates import research_today
from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM

DEFAULTS = {
    "company_count": 1,
    "news_days": 30,
    "risk_tolerance": "Moderate",
    "investment_horizon": "Long",
}


class SyntheticReport(BaseModel):
    """Stand-in final report: the service returns the approved snapshot as-is.

    The service only checks that Discovery was approved, so its lifecycle tests
    need no real ranking or narrative. ``AssembledReport`` has its own tests.
    """

    research_date: date
    industry: str
    risk_tolerance: str
    investment_horizon: str
    executive_summary: str
    industry_outlook: str
    shortlisted_companies: list[dict] = []
    research_limitations: list[str] = []
    conclusion: str


def report_for(inputs):
    return SyntheticReport(
        research_date=inputs["current_date"],
        industry=inputs["industry"],
        risk_tolerance=inputs["risk_tolerance"],
        investment_horizon=inputs["investment_horizon"],
        executive_summary="No eligible candidates in this synthetic test.",
        industry_outlook="Synthetic outlook.",
        shortlisted_companies=[],
        research_limitations=["Synthetic research; no eligible candidates."],
        conclusion="No candidates can be recommended.",
    )


class NeverCalledLLM(CompatibleBedrockLLM):
    def _build_sync_client(self):
        return None

    def supports_function_calling(self):
        return False

    def call(self, *args, **kwargs):
        raise AssertionError("Offline test must not call a model")


class TestExecution(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"STOCK_PICKER_SAVE_OUTPUTS": "false"})
        )
        self.enterContext(
            patch("projects.stock_picker.services.execution.configure_crew")
        )
        self.output_patch = patch(
            "projects.stock_picker.services.execution.execution_output",
            side_effect=lambda *a: nullcontext(),
        )
        self.output_patch.start()
        self.addCleanup(self.output_patch.stop)
        self.auth = self.enterContext(
            patch("projects.stock_picker.services.execution.check_aws_authentication")
        )

        self.env = self.enterContext(
            patch("projects.stock_picker.services.execution.load_environment")
        )
        self.loader = self.enterContext(patch("crewai.project.crew_loader.load_crew"))
        self.crew = Mock()
        self.loader.return_value = self.crew, DEFAULTS.copy()
        self.crew.kickoff.side_effect = self.approve

    def approve(self, *, inputs):
        # Simulates callbacks and storage; it does NOT test native kickoff.
        initialize_research_context(inputs)
        seed_search_scope()
        save_validated_result("generate_final_report", report_for(inputs))
        return "Unvalidated raw output must be ignored."

    def assert_clean(self):
        with self.assertRaises(RuntimeError):
            get_research_context()
        with self.assertRaises(RuntimeError):
            get_validated_result("generate_final_report")

    def test_defaults_overrides_actual_date_and_programmatic_kickoff(self):
        result = execute_stock_picker(
            {"industry": " Technology ", "news_days": 30, "current_date": "1900-01-01"}
        )
        expected = {
            **DEFAULTS,
            "industry": "Technology",
            "news_days": 30,
            "current_date": research_today().isoformat(),
        }
        self.crew.kickoff.assert_called_once_with(inputs=expected)
        self.assertEqual(result.research_date, research_today())
        self.assertIsInstance(result, SyntheticReport)
        self.env.assert_called_once_with()
        self.assertEqual(self.loader.call_args.args[0].name, "crew.jsonc")
        self.assert_clean()

    def test_omitted_news_days_uses_ninety_day_default(self):
        env = {k: v for k, v in os.environ.items() if k != "STOCK_PICKER_NEWS_DAYS"}
        with patch.dict(os.environ, env, clear=True):
            execute_stock_picker({"industry": "Technology"})
        self.assertEqual(self.crew.kickoff.call_args.kwargs["inputs"]["news_days"], 90)

    def test_invalid_inputs_never_kickoff(self):
        for changes in (
            {"industry": " "},
            {"company_count": 11},
            {"company_count": True},
            {"news_days": 0},
            {"risk_tolerance": "unknown"},
            {"investment_horizon": "unknown"},
            {"unexpected": "value"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                execute_stock_picker({"industry": "Technology", **changes})
        with self.assertRaises(ValidationError):
            execute_stock_picker()
        with self.assertRaises(ValueError):
            execute_stock_picker([])
        self.crew.kickoff.assert_not_called()
        self.assert_clean()

    def test_no_approved_report_does_not_fall_back_to_raw_output(self):
        self.crew.kickoff.side_effect = lambda **kwargs: report_for(
            {**DEFAULTS, "industry": "Technology", "current_date": research_today()}
        )
        with self.assertRaisesRegex(RuntimeError, "guardrail-approved final report"):
            execute_stock_picker({"industry": "Technology"})
        self.assert_clean()

    def test_exception_after_storage_cleans_both_context_variables(self):
        def fail(**kwargs):
            self.approve(**kwargs)
            raise RuntimeError("Synthetic agent failure")

        self.crew.kickoff.side_effect = fail
        with self.assertRaisesRegex(RuntimeError, "Synthetic agent failure"):
            execute_stock_picker({"industry": "Technology"})
        self.assert_clean()

    def test_loader_failure_restores_enclosing_context(self):
        with research_execution_scope():
            enclosing = {
                **DEFAULTS,
                "industry": "Outer",
                "current_date": research_today(),
            }
            initialize_research_context(enclosing)
            save_validated_result("generate_final_report", report_for(enclosing))
            self.loader.side_effect = RuntimeError("Synthetic configuration failure")
            with self.assertRaisesRegex(RuntimeError, "configuration failure"):
                execute_stock_picker({"industry": "Inner"})
            self.assertEqual(get_research_context().industry, "Outer")
            self.assertEqual(
                get_validated_result("generate_final_report").industry, "Outer"
            )
        self.assert_clean()

    def test_each_request_loads_fresh_crew_and_cannot_reuse_previous_report(self):
        second = Mock()
        second.kickoff.return_value = "raw output"
        self.loader.side_effect = [
            (self.crew, DEFAULTS.copy()),
            (second, DEFAULTS.copy()),
        ]
        self.assertEqual(execute_stock_picker({"industry": "First"}).industry, "First")
        with self.assertRaisesRegex(RuntimeError, "guardrail-approved"):
            execute_stock_picker({"industry": "Second"})
        self.assertEqual(self.loader.call_count, 2)
        second.kickoff.assert_called_once()
        self.assert_clean()

    def test_approved_snapshot_content_is_returned_without_llm_recopy(self):
        def approve_other_class(*, inputs):
            initialize_research_context(inputs)
            seed_search_scope()

            # Simulate JSONC's alternate module identity without reimporting it.
            class OtherReport(SyntheticReport):
                pass

            save_validated_result(
                "generate_final_report",
                OtherReport.model_validate(report_for(inputs).model_dump()),
            )

        self.crew.kickoff.side_effect = approve_other_class
        self.assertEqual(
            execute_stock_picker({"industry": "Technology"}).industry, "Technology"
        )
        self.assert_clean()

    def test_authentication_failure_never_starts_crew_and_cleans_context(self):
        from shared.providers.aws.auth import AWSAuthenticationError

        self.auth.side_effect = AWSAuthenticationError("Synthetic expired session")
        with self.assertRaises(AWSAuthenticationError):
            execute_stock_picker({"industry": "Technology"})
        self.crew.kickoff.assert_not_called()
        self.assert_clean()

    def test_environment_is_loaded_before_crew_construction(self):
        events = []
        self.env.side_effect = lambda: events.append("environment")

        def load(path):
            events.append("loader")
            return self.crew, DEFAULTS.copy()

        self.loader.side_effect = load
        execute_stock_picker({"industry": "Technology"})
        self.assertEqual(events, ["environment", "loader"])

    def test_native_sync_callback_task_guardrail_retry_and_cleanup(self):
        # A deliberately small sequential crew tests the native synchronous path,
        # not manager delegation, provider calls or timeout/background workers.
        def report_guardrail(output):
            # Validate only; the task callback publishes after native success,
            # mirroring the application's ValidatedTask boundary.
            report = output.pydantic
            if report.industry != get_research_context().industry:
                return False, "Report industry does not match the research request."
            return True, output

        agent = Agent(
            role="Offline reporter",
            goal="Return synthetic report",
            backstory="Test fixture",
            llm=NeverCalledLLM(model="offline"),
        )
        task = Task(
            name="generate_final_report",
            description="Report for {industry} on {current_date}",
            expected_output="Approved report",
            agent=agent,
            output_pydantic=SyntheticReport,
            guardrail=report_guardrail,
            guardrail_max_retries=2,
            callback=lambda output: publish_task_result(
                "generate_final_report", output.pydantic
            ),
        )
        crew = Crew(
            agents=[agent],
            tasks=[task],
            before_kickoff_callbacks=[initialize_research_context],
            memory=False,
            planning=False,
            tracing=False,
        )
        self.loader.return_value = crew, DEFAULTS.copy()
        attempts = []

        def respond(_agent, **kwargs):
            context = get_research_context()
            seed_search_scope()
            attempts.append(context.industry)
            inputs = context.model_dump(mode="json")
            approved = report_for(inputs)
            if len(attempts) == 1:
                approved.industry = "Wrong industry triggers guardrail retry"
            return approved

        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "STOCK_PICKER_SAVE_OUTPUTS": "true",
                    "STOCK_PICKER_OUTPUT_DIR": directory,
                },
            )
        )
        self.output_patch.stop()
        printed = StringIO()
        with (
            redirect_stdout(printed),
            patch.object(Agent, "execute_task", autospec=True, side_effect=respond),
        ):
            result = execute_stock_picker({"industry": "Technology"})
        self.assertIn("task generate_final_report: started", printed.getvalue())
        self.assertIn("task generate_final_report: completed", printed.getvalue())
        self.assertIn('"outcome": "succeeded"', printed.getvalue())
        self.assertTrue(list(Path(directory).glob("*/06_final_report.json")))
        self.assertTrue(list(Path(directory).glob("*/06_final_report.md")))
        self.assertEqual(attempts, ["Technology", "Technology"])
        self.assertEqual(result.industry, "Technology")
        self.assertIsNotNone(task.output)
        self.assert_clean()
