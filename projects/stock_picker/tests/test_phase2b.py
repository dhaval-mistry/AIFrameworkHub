"""Phase 2B: real native parsing and task lifecycle; AWS transport is mocked."""

import json
import tempfile
import unittest
from copy import deepcopy
from datetime import date
from unittest.mock import patch

from contract_fixtures import seed_contracts
from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError
from qualitative_native_fixtures import native_response
from test_hybrid_scoring import create_research
from test_phase2a import native_scope_run
from test_research_search import INPUTS

from projects.stock_picker.guardrails.financial_research import (
    financial_research_guardrail,
)
from projects.stock_picker.models.common import StrictContract
from projects.stock_picker.models.financial import (
    FinancialCompanyContract,
    FinancialContract,
)
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    execution_activity,
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.research_contracts import validate_research
from projects.stock_picker.services.research_validation import research_json_text


class StrictFinancialControl(StrictContract):
    """Original envelope behavior: strict leaf parsing, no preparation hook."""

    research_date: date
    industry: str
    companies: list[FinancialCompanyContract]


class TestPhase2B(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        seed_contracts(create_research())
        self.approved = StockPickerInput.from_approved()

    def test_native_unknown_normalization_preserves_fields_and_original(self):
        for stage, key in (("financial", "F06"), ("market", "M03"), ("risk", "R01")):
            model = getattr(self.approved, stage)
            for status in ("UNAVAILABLE", "UNVERIFIED"):
                with self.subTest(stage=stage, status=status):
                    raw = model.model_dump(mode="json")
                    p = raw["companies"][0][key]
                    p.update(status=status, reason="OFFLINE: not verified")
                    original = deepcopy(raw)
                    notices = []
                    with execution_activity(
                        lambda kind, notices=notices, **data: notices.append(
                            (kind, data)
                        )
                    ):
                        result, _ = native_response(raw, type(model))
                    parsed = result
                    actual = getattr(parsed.companies[0], key).model_dump(mode="json")
                    self.assertEqual(actual, {**p, "value": None})
                    self.assertEqual(raw, original)
                    self.assertTrue(any(k == "research_validation" for k, _ in notices))

    def test_native_financial_failures_quarantine_only_implicated_parameters(self):
        # Reconstruct recorded failure shapes, not a claim to reproduce missing raw SDK payloads.
        for field, changes in (
            ("F02", {"period_start": "2026-12-01", "period_end": "2026-10-01"}),
            ("F10", {"currency": None}),
            ("F11", {"unit": "dollars"}),
            ("F08", {"measure": "operating_cash_flow"}),
            ("F03", {"value": "123"}),
            ("F03", {"value": True}),
        ):
            with self.subTest(field=field, changes=changes):
                raw = self.approved.financial.model_dump(mode="json")
                raw["companies"][0][field].update(changes)
                response, _ = native_response(raw, FinancialContract)
                result = response
                p = getattr(result.companies[0], field)
                self.assertEqual(p.status, "UNVERIFIED")
                self.assertIsNone(p.value)
                self.assertTrue(p.reason.startswith("Python validation:"))
                self.assertEqual(
                    result.companies[0].F01, self.approved.financial.companies[0].F01
                )
                self.assertIsNone(p.currency)

    def test_missing_incompatible_and_undefined_parameters(self):
        raw = self.approved.financial.model_dump(mode="json")
        del raw["companies"][0]["F11"]
        result, _ = native_response(raw, FinancialContract)
        self.assertIsNone(result.companies[0].F11.value)
        raw = self.approved.financial.model_dump(mode="json")
        raw["companies"][0]["F03"]["basis"] = "non-GAAP"
        result, _ = native_response(raw, FinancialContract)
        parsed = result
        self.assertIsNone(
            parsed.companies[0].F01.value
        )  # No arbitrary signature winner.
        self.assertEqual(
            parsed.companies[0].F10, self.approved.financial.companies[0].F10
        )
        for location in ("envelope", "company", "parameter", "identity"):
            raw = self.approved.financial.model_dump(mode="json")
            if location == "envelope":
                raw["extra"] = 1
            elif location == "company":
                raw["companies"][0]["F12"] = {}
            elif location == "parameter":
                raw["companies"][0]["F01"]["extra"] = 1
            else:
                del raw["companies"][0]["ticker"]
            with (
                self.subTest(location=location),
                self.assertRaises((ValueError, RuntimeError)),
            ):
                native_response(raw, FinancialContract)

    def test_stated_period_without_start_is_kept_but_never_mixed(self):
        # Live Test #5 shape: NVIDIA's release states only "third quarter ended
        # October 25, 2026", so the agent reported period_start null.
        approved = self.approved.financial.companies[0]
        flows = [
            k
            for k in ("F01", "F02", "F03", "F04", "F05", "F08", "F09")
            if getattr(approved, k).status == "AVAILABLE"
        ]
        self.assertGreater(len(flows), 1)
        raw = self.approved.financial.model_dump(mode="json")
        for key in flows:
            raw["companies"][0][key]["period_start"] = None
        result, _ = native_response(raw, FinancialContract)
        for key in flows:
            p = getattr(result.companies[0], key)
            self.assertEqual(p.status, "AVAILABLE", key)
            self.assertEqual(p.value, getattr(approved, key).value)
            self.assertIsNone(p.period_start)  # Never derived by Python.
            self.assertEqual(p.period_end, getattr(approved, key).period_end)
        validate_research(result, "financial")  # Evidence checks still apply.

        # One figure without a start next to others with one is a different
        # signature: no winner is chosen, so every statement figure is set aside.
        raw = self.approved.financial.model_dump(mode="json")
        raw["companies"][0][flows[0]]["period_start"] = None
        result, _ = native_response(raw, FinancialContract)
        for key in flows:
            p = getattr(result.companies[0], key)
            self.assertEqual(p.status, "UNVERIFIED", key)
            self.assertIn("Incompatible financial reporting periods", p.reason)

        # The period type and end date remain required.
        for field in ("period_end", "period_type"):
            with self.subTest(field=field):
                raw = self.approved.financial.model_dump(mode="json")
                raw["companies"][0][flows[0]].update(period_start=None, **{field: None})
                result, _ = native_response(raw, FinancialContract)
                p = getattr(result.companies[0], flows[0])
                self.assertEqual(p.status, "UNVERIFIED")
                self.assertIn("require reporting metadata", p.reason)

    def test_context_evidence_quarantine_and_no_guard_publication(self):
        for stage, key in (("financial", "F01"), ("market", "M03"), ("risk", "R01")):
            model = getattr(self.approved, stage).model_copy(deep=True)
            getattr(model.companies[0], key).evidence_ids = ["UNAUTHORIZED"]
            with self.assertRaisesRegex(ValueError, "Unknown collected"):
                validate_research(model, stage)
            validate_research(model, stage, recover=True)
            p = getattr(model.companies[0], key)
            self.assertEqual(
                (p.status, p.value, p.evidence_ids), ("UNVERIFIED", None, [])
            )
            validate_research(model, stage)
        old = get_validated_result("research_financials")
        raw = old.model_dump(mode="json")
        raw["companies"][0]["F01"]["evidence_ids"] = ["UNAUTHORIZED"]
        ok, output = financial_research_guardrail(
            TaskOutput(description="OFFLINE", agent="financial", raw=json.dumps(raw))
        )
        self.assertTrue(ok)
        self.assertIsNone(output.pydantic.companies[0].F01.value)
        self.assertEqual(old, get_validated_result("research_financials"))

    def test_text_cleanup_is_unambiguous_and_global_contract_stays_strict(self):
        raw = self.approved.financial.model_dump_json()
        self.assertEqual(
            json.loads(
                research_json_text("Here is the result:\n```json\n" + raw + "\n```")
            ),
            json.loads(raw),
        )
        for text in (raw + raw, '{"research_date":', '{"a":1,"a":2}', "[" + raw + "]"):
            with self.subTest(text=text[:30]), self.assertRaises(ValueError):
                research_json_text(text)
        parameter = type(self.approved.financial.companies[0].F01)
        raw = self.approved.financial.companies[0].F01.model_dump()
        raw.update(status="UNVERIFIED", reason="unknown")
        with self.assertRaises(ValidationError):
            parameter.model_validate(raw)

    def test_multi_company_query_length_before_budget_reservation(self):
        from types import SimpleNamespace

        for length in (199, 200, 201):
            with self.subTest(length=length), research_execution_scope():
                initialize_research_context(INPUTS)
                seed_contracts(create_research())
                d = get_validated_result("find_trending_companies")
                # Financial valuation template is fixed; size only approved identity fields.
                suffix = "valuation trailing P/E forward P/E approved listing currency"
                for c in d.companies:
                    c.D01.value = "A"
                base = (
                    "; ".join(
                        f'"{c.company_name}" {c.ticker} {c.D03.value}'
                        for c in d.companies
                    )
                    + " "
                    + suffix
                )
                d.companies[0].D01.value += "X" * (length - len(base))
                save_validated_result("find_trending_companies", d)
                notices = []
                with (
                    execution_activity(
                        lambda kind, notices=notices, **data: notices.append(kind)
                    ),
                    patch(
                        "shared.providers.aws.web_search.subprocess.run",
                        return_value=SimpleNamespace(stdout='{"results":[]}'),
                    ) as transport,
                ):
                    if length > 200:
                        with self.assertRaisesRegex(ValueError, "201.*fewer approved"):
                            research_search(
                                "financial",
                                company_tickers=[c.ticker for c in d.companies],
                                intent="valuation",
                            )
                        transport.assert_not_called()
                        self.assertNotIn("budget", notices)
                    else:
                        research_search(
                            "financial",
                            company_tickers=[c.ticker for c in d.companies],
                            intent="valuation",
                        )
                        transport.assert_called_once()

    def test_native_workflow_quarantine_reaches_python_and_permanent_failure_blocks(
        self,
    ):
        def malformed(title, raw):
            if title == "FinancialContract":
                raw["companies"][0]["F02"]["period_start"] = "2099-01-01"
            if title == "MarketContract":
                raw["companies"][0]["M03"]["evidence_ids"] = ["FAKE"]
            if title == "RiskContract":
                raw["companies"][0]["R01"]["value"] = [
                    {
                        "description": "",
                        "severity": "high",
                        "potential_impact": "OFFLINE invalid fixture",
                        "evidence_ids": raw["companies"][0]["R01"]["evidence_ids"],
                    }
                ]
            return raw

        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(folder, 2, transform=malformed)
            self.assertIsNone(error)
            self.assertIsNotNone(result)
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertTrue(summary["final_report_available"])
            self.assertTrue(all(t["guardrail_retries"] == 0 for t in summary["tasks"]))
            self.assertEqual(len(calls), 6)  # No conversion/recovery calls.
            self.assertIn("QUARANTINED", (run / "activity.log").read_text())
            self.assertIn("FAKE", (run / "research_validation.jsonl").read_text())
            self.assertTrue((run / "06_final_report.md").exists())
        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(
                folder, 2, callback_failure="research_financials"
            )
            self.assertIsNone(result)
            self.assertIn("callback failure", error)
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertNotIn("research_financials", summary["approved_outputs"])
            self.assertIn("analyze_market", summary["approved_outputs"])
            self.assertIn("evaluate_risks", summary["approved_outputs"])
            self.assertFalse(any(c["schema"] == "RankingAnalysis" for c in calls))
            self.assertFalse((run / "02_financial_research.json").exists())

    def test_native_text_wrapper_cleanup_and_malformed_output_fail_closed(self):
        for malformed in (False, True):

            def text(title, value, attempt, malformed=malformed):
                if title == "DiscoveryContract":
                    return (
                        '{"research_date":'
                        if malformed
                        else "Research result:\n```json\n" + value + "\n```"
                    )
                return value

            with (
                self.subTest(malformed=malformed),
                tempfile.TemporaryDirectory() as folder,
            ):
                result, run, calls, error = native_scope_run(
                    folder, 0, text_transform=text
                )
                self.assertTrue(all(c["schema"] == "DiscoveryContract" for c in calls))
                if malformed:
                    self.assertIsNone(result)
                    self.assertIsNotNone(error)
                    self.assertFalse((run / "01_discovery.json").exists())
                else:
                    self.assertIsNone(error)
                    self.assertEqual(result.status, "no_companies_found")
                    self.assertEqual(len(calls), 1)
                self.assertTrue((run / "research_validation.jsonl").exists())

    def test_native_metadata_and_discovery_unknown_identity_remain_rejected(self):
        from projects.stock_picker.guardrails.company_discovery import (
            company_discovery_guardrail,
        )
        from projects.stock_picker.models.company import DiscoveryContract

        raw = self.approved.financial.model_dump(mode="json")
        raw["research_date"] = "not-a-date"
        with self.assertRaises((RuntimeError, ValueError)):
            native_response(raw, FinancialContract)
        raw = self.approved.discovery.model_dump(mode="json")
        raw["companies"][0]["D02"].update(
            status="UNVERIFIED", reason="OFFLINE unknown ticker"
        )
        result, _ = native_response(raw, DiscoveryContract)
        self.assertIsNone(result.companies[0].D02.value)
        ok, error = company_discovery_guardrail(
            TaskOutput(
                description="OFFLINE", agent="discovery", raw=result.model_dump_json()
            )
        )
        self.assertFalse(ok)
        self.assertIn("D02", error)

    def test_publication_failure_removes_approval_and_preserves_siblings(self):
        from projects.stock_picker.runtime_context import (
            publish_task_result,
            validated_result_persistence,
        )

        def fail(*args):
            raise OSError("OFFLINE storage failure")

        with validated_result_persistence(fail), self.assertRaises(OSError):
            publish_task_result("research_financials", self.approved.financial)
        with self.assertRaises(RuntimeError):
            get_validated_result("research_financials")
        self.assertEqual(get_validated_result("analyze_market"), self.approved.market)
        self.assertEqual(get_validated_result("evaluate_risks"), self.approved.risk)

    def test_revalidation_does_not_duplicate_diagnostics(self):
        raw = self.approved.financial.model_dump(mode="json")
        raw["companies"][0]["F01"]["value"] = "invalid number"
        events = []
        with execution_activity(lambda kind, **data: events.append((kind, data))):
            candidate = FinancialContract.model_validate(raw)
            FinancialContract.model_validate(raw)
            FinancialContract.model_validate(candidate.model_dump())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][1]["diagnostics"][0]["path"], "AAA.F01")
        self.assertIn("invalid number", events[0][1]["original_raw_json"])

    def test_native_control_reproduces_unknown_value_failure_before_preparation(self):
        raw = self.approved.financial.model_dump(mode="json")
        raw["companies"][0]["F06"].update(
            status="UNVERIFIED", reason="OFFLINE unsupported debt"
        )
        with self.assertRaisesRegex(RuntimeError, "null value"):
            native_response(raw, StrictFinancialControl)
        result, _ = native_response(raw, FinancialContract)
        self.assertIsNone(result.companies[0].F06.value)

    def test_all_unusable_parameters_remain_valid_research_not_task_failure(self):
        def unusable(title, raw):
            prefix = {
                "FinancialContract": "F",
                "MarketContract": "M",
                "RiskContract": "R",
            }.get(title)
            if prefix:
                for c in raw["companies"]:
                    for name in list(c):
                        if name.startswith(prefix):
                            c[name] = None
            if title == "RankingAnalysis":
                for c in raw["companies"]:
                    for name in ("competitive_advantage", "risk_profile"):
                        c[name] = {
                            "status": "UNVERIFIED", "value": None, "evidence_ids": [],
                            "reason": "OFFLINE fixture: no supported research available",
                        }
            return raw

        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(folder, 2, transform=unusable)
            self.assertIsNone(error)
            self.assertEqual(len(calls), 6)
            self.assertEqual(len(result.ranking.companies), 0)
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertTrue(
                all(
                    q["data_status"] == "no_usable_parameters"
                    for q in summary["research_quality"].values()
                )
            )
            self.assertEqual(summary["failed_tasks"], [])
            self.assertTrue((run / "06_final_report.md").exists())
