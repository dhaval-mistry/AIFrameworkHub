"""Native CrewAI/Bedrock execution with mocked AWS transport, never paid work."""

import importlib
import json
import os
import sys
import tempfile
import traceback
import unittest
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier, Lock
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from contract_fixtures import judgments, migrate, seed_contracts
from crewai.events.event_bus import crewai_event_bus
from crewai.llms.providers.bedrock.completion import BedrockCompletion
from crewai.project.crew_loader import load_crew
from crewai.tasks.task_output import TaskOutput
from fixture_builders import RESEARCH_DATE, create_company, create_result
from qualitative_native_fixtures import aws_response
from test_hybrid_scoring import create_research
from test_research_search import INPUTS, seed_search_scope

from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.models.report import ReportNarrative
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
)
from projects.stock_picker.services.artifacts import archive_run
from projects.stock_picker.services.execution import execute_stock_picker
from projects.stock_picker.services.research_contracts import validate_company_scope
from shared.environment import REPOSITORY_ROOT
from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM


def native_scope_run(
    directory,
    count,
    *,
    retry=False,
    bad_discovery=False,
    transform=None,
    callback_failure=None,
    text_transform=None,
    provider_failure=None,
    provider_error_code="ThrottlingException",
    save_outputs=True,
):
    """Mock only transport/auth/date and seed synthetic *collected* extracts.

    No Agent.execute_task, LLM.call, Pydantic, task execution, guard or scoring
    function is mocked. Fixture evidence is not pre-approved research.
    """
    module = ModuleType("llm_config")
    module.specialist_llm = CompatibleBedrockLLM(
        model="deepseek.v3.2", region_name="us-east-2"
    )
    models, calls, attempts = {}, [], Counter()
    lock, gate = Lock(), Barrier(3)

    def initialize(inputs):
        initialize_research_context(inputs)
        d = create_result([create_company(t) for t in ("AAA", "BBB")[:count]])
        models["DiscoveryContract"] = migrate("discovery", d)
        if not count:
            return inputs
        legacy = create_research()
        for result in legacy[:3]:
            result.companies = result.companies[:count]
        legacy[1].news_days = inputs["news_days"]
        for stage, value in zip(("financial", "market", "risk"), legacy[:3]):
            model = migrate(stage, value)
            models[type(model).__name__] = model
        models["RankingAnalysis"] = RankingAnalysis(
            companies=judgments(
                legacy[3][:count], models["MarketContract"], models["RiskContract"]
            ),
            analysis="OFFLINE native transport fixture analysis, approved research only.",
        )
        models["ReportNarrative"] = ReportNarrative(
            **{
                k: "OFFLINE native transport fixture narrative; not live research."
                for k in (
                    "executive_summary",
                    "industry_outlook",
                    "financial_analysis",
                    "market_analysis",
                    "risk_analysis",
                    "expert_conclusion",
                )
            },
            evidence_ids=[],
        )
        return inputs

    def converse(**request):
        tools = request.get("toolConfig", {}).get("tools", [])
        schema = next(
            (
                t["toolSpec"]["inputSchema"]["json"]
                for t in tools
                if t["toolSpec"]["name"] == "structured_output"
            ),
            None,
        )
        # Respect the installed executor's wire path: tool-enabled agents can
        # request a text final answer; response-model calls use native Pydantic.
        text = json.dumps(request)
        title = (
            schema["title"]
            if schema is not None
            else next(
                title
                for marker, title in (
                    ("Return ReportNarrative", "ReportNarrative"),
                    ("Return RankingAnalysis", "RankingAnalysis"),
                    ("F01 revenue", "FinancialContract"),
                    ("M01 industry outlook", "MarketContract"),
                    ("R01 financial", "RiskContract"),
                    ("D01 company name", "DiscoveryContract"),
                )
                if marker in text
            )
        )
        with lock:
            attempts[title] += 1
            attempt = attempts[title]
            entry = {
                "schema": title,
                "attempt": attempt,
                "timestamp": datetime.now(UTC).isoformat(),
                "request": deepcopy(request),
                "native_response_schema": schema is not None,
            }
            calls.append(entry)
        if (
            title in {"FinancialContract", "MarketContract", "RiskContract"}
            and attempt == 1
        ):
            gate.wait(timeout=20)  # Real worker overlap, not a timing guess.
        if provider_failure == title:
            entry["provider_error_code"] = provider_error_code
            from botocore.exceptions import ClientError

            if provider_error_code == "PythonError":
                raise RuntimeError("OFFLINE unknown application error")
            if provider_error_code == "KeyboardInterrupt":
                raise KeyboardInterrupt("OFFLINE user cancellation")
            raise ClientError(
                {
                    "Error": {
                        "Code": provider_error_code,
                        "Message": "OFFLINE transport exhaustion fixture",
                    }
                },
                "Converse",
            )
        payload = models[title].model_dump(mode="json")
        if transform is not None:
            payload = transform(title, payload)
        if title == "DiscoveryContract" and bad_discovery:
            # Still invalid with zero companies: the date is always checked.
            payload["research_date"] = "2000-01-01"
        if title == "FinancialContract" and retry and attempt == 1:
            payload["companies"][0]["ticker"] = "UNEXPECTED"
        if schema is not None:
            response = aws_response(payload)
            entry["response"] = deepcopy(response)
            return response
        response = {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "text": text_transform(title, json.dumps(payload), attempt)
                            if text_transform
                            else json.dumps(payload)
                        }
                    ],
                }
            },
            "stopReason": "end_turn",
            "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
        }
        entry["response"] = deepcopy(response)
        return response

    client = SimpleNamespace(converse=Mock(side_effect=converse))
    with ExitStack() as stack:
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "STOCK_PICKER_SAVE_OUTPUTS": str(save_outputs).lower(),
                    "STOCK_PICKER_OUTPUT_DIR": str(directory),
                    "STOCK_PICKER_VERBOSE": "false",
                },
            )
        )
        stack.enter_context(patch.dict(sys.modules, {"llm_config": module}))
        stack.enter_context(
            patch.object(BedrockCompletion, "_build_sync_client", return_value=client)
        )
        crew, defaults = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
        crew.before_kickoff_callbacks = [initialize]
        if callback_failure:

            def fail_after_validation(_output):
                raise RuntimeError("OFFLINE permanent post-validation callback failure")

            next(
                t for t in crew.tasks if t.name == callback_failure
            ).callback = fail_after_validation
        stack.enter_context(
            patch("crewai.project.crew_loader.load_crew", return_value=(crew, defaults))
        )
        stack.enter_context(
            patch(
                "projects.stock_picker.services.execution.research_today",
                return_value=RESEARCH_DATE,
            )
        )
        stack.enter_context(
            patch("projects.stock_picker.services.execution.check_aws_authentication")
        )
        stack.enter_context(
            patch(
                "shared.providers.aws.web_search.subprocess.run",
                side_effect=AssertionError("Native fixture must not search"),
            )
        )
        # The service accepts one ticker; widen only its input adapter so the
        # two-company scope, barrier and ranking paths stay covered.
        stack.enter_context(
            patch(
                "projects.stock_picker.services.execution.one_ticker",
                lambda inputs: {"tickers": ["AAA", "BBB"]},
            )
        )
        error, error_trace = None, None
        try:
            result = execute_stock_picker({"ticker": "AAA"})
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - native guardrail exhaustion raises plain Exception; retain diagnostic evidence.
            result, error = None, str(exc)
            error_trace = traceback.format_exc()
        crewai_event_bus.flush()
        for t in crew.tasks[1:4]:
            assert t._research_description is None
            assert (
                "\nAuthoritative approved Discovery (only company scope"
                not in t.description
            )
    if not save_outputs:
        return result, None, calls, error
    run = max(
        Path(directory).glob("*/execution_summary.json"),
        key=lambda p: p.stat().st_mtime,
    ).parent
    (run / "native_transport_fixture.json").write_text(
        json.dumps(
            {
                "offline_fixture": True,
                "actual_paid_calls": 0,
                "attempts": dict(attempts),
                "error": error,
                "traceback": error_trace,
                "calls": calls,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return result, run, calls, error


class TestPhase2A(unittest.TestCase):
    def test_company_input_scope_also_works_under_native_project_module_alias(self):
        # CrewAI can load project models under a shorter module identity. Scope
        # validation must not depend on a two-level relative package import.
        with (
            research_execution_scope(),
            patch.object(
                sys, "path", [str(REPOSITORY_ROOT / "projects/stock_picker"), *sys.path]
            ),
        ):
            seed_contracts(create_research())
            alias = importlib.import_module("models.stock_picker_input")
            result = alias.StockPickerInput.from_approved()
            self.assertEqual(
                {c.ticker for c in result.discovery.companies}, {"AAA", "BBB"}
            )

    def test_all_research_guards_reject_wrong_sets_without_replacing_approval(self):
        from projects.stock_picker.guardrails.financial_research import (
            financial_research_guardrail,
        )
        from projects.stock_picker.guardrails.market_analysis import (
            market_analysis_guardrail,
        )
        from projects.stock_picker.guardrails.risk_analysis import (
            risk_analysis_guardrail,
        )

        with research_execution_scope():
            seed_contracts(create_research())
            for name, guard in (
                ("research_financials", financial_research_guardrail),
                ("analyze_market", market_analysis_guardrail),
                ("evaluate_risks", risk_analysis_guardrail),
            ):
                approved = get_validated_result(name)
                for change in ("unexpected", "missing", "duplicate"):
                    with self.subTest(task=name, change=change):
                        wrong = approved.model_copy(deep=True)
                        if change == "unexpected":
                            wrong.companies[0].ticker = "UNEXPECTED"
                        elif change == "missing":
                            wrong.companies.pop()
                        else:
                            wrong.companies.append(
                                wrong.companies[0].model_copy(deep=True)
                            )
                        ok, message = guard(
                            TaskOutput(
                                description="OFFLINE rejected scope",
                                agent="offline",
                                raw=wrong.model_dump_json(),
                                pydantic=wrong,
                            )
                        )
                        self.assertFalse(ok)
                        for field in (
                            "expected=",
                            "missing=",
                            "unexpected=",
                            "duplicates=",
                        ):
                            self.assertIn(field, message)
                        self.assertEqual(
                            get_validated_result(name).model_dump(),
                            approved.model_dump(),
                        )

    def test_native_transport_zero_one_and_multiple_with_retry(self):
        for count in (0, 1, 2):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as folder:
                result, run, calls, error = native_scope_run(
                    folder, count, retry=bool(count)
                )
                self.assertIsNone(error)
                summary = json.loads((run / "execution_summary.json").read_text())
                if count == 0:
                    self.assertEqual(result.status, "no_companies_found")
                    self.assertEqual(
                        {c["schema"] for c in calls}, {"DiscoveryContract"}
                    )
                    self.assertEqual(len(summary["skipped_tasks"]), 5)
                    self.assertEqual(
                        [t["status"] for t in summary["tasks"]],
                        ["completed"] + ["skipped"] * 5,
                    )
                    self.assertTrue((run / "execution_status.md").exists())
                    for name in (
                        "02_financial_research.json",
                        "04_risk_analysis.json",
                        "05_hybrid_scoring.json",
                        "06_final_report.json",
                    ):
                        self.assertFalse((run / name).exists())
                else:
                    self.assertEqual(len(result.research.discovery.companies), count)
                    self.assertEqual(
                        {c["schema"] for c in calls},
                        {
                            "DiscoveryContract",
                            "FinancialContract",
                            "MarketContract",
                            "RiskContract",
                            "RankingAnalysis",
                            "ReportNarrative",
                        },
                    )
                    self.assertEqual(summary["skipped_tasks"], {})
                    self.assertEqual(summary["tasks"][1]["guardrail_retries"], 1)
                    self.assertTrue(
                        all(t["status"] == "completed" for t in summary["tasks"])
                    )
                    if count == 1:
                        self.assertTrue(
                            any(
                                "Requested 2 companies; approved 1" in text
                                for text in result.research_limitations
                            )
                        )
                    expected = result.research.discovery.model_dump_json()
                    for call in calls:
                        if not call["native_response_schema"] and call["schema"] in {
                            "FinancialContract",
                            "MarketContract",
                            "RiskContract",
                        }:
                            # Requests must retain the same full authoritative snapshot,
                            # even while retry context contains an unexpected company.
                            text = " ".join(
                                block.get("text", "")
                                for message in call["request"]["messages"]
                                for block in message["content"]
                            )
                            self.assertIn(expected, text)
                archive = archive_run(run)
                from zipfile import ZipFile

                with ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                    manifest = json.loads(z.read("MANIFEST.json"))
                    self.assertEqual(manifest["unavailable"], [])
                    if count == 0:
                        self.assertIn(
                            "06_final_report.json",
                            manifest["intentionally_not_produced"],
                        )

    def test_failed_discovery_is_not_an_approved_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(folder, 0, bad_discovery=True)
            self.assertIsNone(result)
            self.assertIsNotNone(error)
            self.assertTrue(all(c["schema"] == "DiscoveryContract" for c in calls))
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertEqual(summary["outcome"], "failed")
            self.assertEqual(summary["tasks"][0]["status"], "failed")
            self.assertEqual(len(summary["skipped_tasks"]), 5)
            self.assertFalse((run / "execution_status.json").exists())

    def test_scope_errors_identify_all_sets_and_reject_search_before_transport(self):
        with self.assertRaises(ValueError) as example:
            validate_company_scope(["BBB", "AAA"], ["AAA", "CCC"], "financial")
        self.assertEqual(
            str(example.exception),
            "financial company scope mismatch: expected=['AAA', 'BBB']; received=['AAA', 'CCC']; missing=['BBB']; unexpected=['CCC']; duplicates=[].",
        )
        for actual in (["AAA", "CCC"], ["AAA"], ["AAA", "AAA", "BBB"]):
            with (
                self.subTest(actual=actual),
                self.assertRaisesRegex(
                    ValueError, "expected=.*missing=.*unexpected=.*duplicates="
                ),
            ):
                validate_company_scope(["AAA", "BBB"], actual, "financial")
        with (
            research_execution_scope(),
            patch("shared.providers.aws.web_search.subprocess.run") as transport,
        ):
            initialize_research_context(INPUTS)
            seed_search_scope()
            for kwargs in (
                {"company_tickers": ["EVIL"], "intent": "financial_results"},
                {
                    "company_tickers": ["AAA"],
                    "intent": "financial_results",
                    "query": "unapproved company",
                },
                {"company_tickers": [], "intent": "financial_results"},
                {"company_tickers": ["AAA"], "intent": "recent_news"},
            ):
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    research_search("financial", **kwargs)
            transport.assert_not_called()
            self.assertEqual(
                get_validated_result("find_trending_companies").companies[0].ticker,
                "AAA",
            )
            transport.return_value = SimpleNamespace(stdout='{"results":[]}')
            research_search(
                "financial", company_tickers=[" aaa "], intent="financial_results"
            )
            command = transport.call_args.args[0]
            query = command[command.index("--search-query") + 1]
            self.assertIn('"OFFLINE Fab" AAA NASDAQ', query)
            self.assertNotIn("UNEXPECTED", query)
            self.assertEqual(transport.call_count, 1)
