import json
import tempfile
import unittest

from phase3_native_fixtures import native_search_run


class TestPhase3(unittest.TestCase):
    def test_native_search_to_report_without_seeded_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, searches, error = native_search_run(folder)
            self.assertIsNone(error, error)
            self.assertIsNotNone(result)
            self.assertEqual(len(searches), 9)
            self.assertEqual(len(calls), 10)
            self.assertEqual(len(result.research.discovery.companies), 2)
            summary = json.loads((run / "execution_summary.json").read_text())
            self.assertEqual(summary["outcome"], "succeeded")
            counts = summary["observed_native_events"]
            self.assertEqual(counts["llm_completed_calls"], len(calls))
            self.assertEqual(counts["input_tokens_reported"], 100 * len(calls))
            self.assertEqual(counts["output_tokens_reported"], 20 * len(calls))
            self.assertEqual(summary["python_scoring_invocations"], 1)
            events = [
                json.loads(l) for l in (run / "events.jsonl").read_text().splitlines()
            ]
            names = {"research_financials", "analyze_market", "evaluate_risks"}
            starts = [
                e["timestamp"]
                for e in events
                if e["type"] == "task_started" and e.get("task_name") in names
            ]
            ends = [
                e["timestamp"]
                for e in events
                if e["type"] == "task_completed" and e.get("task_name") in names
            ]
            rank = next(
                e["timestamp"]
                for e in events
                if e["type"] == "task_started"
                and e.get("task_name") == "rank_companies"
            )
            self.assertLess(max(starts), min(ends))
            self.assertGreater(rank, max(ends))
            self.assertTrue(
                all(
                    c["stage"] not in {"ranking", "report"}
                    or not any(
                        "search" in t["toolSpec"]["name"].lower()
                        for t in c["request"].get("toolConfig", {}).get("tools", [])
                    )
                    for c in calls
                )
            )

    def test_native_discovery_retrieval_retry_and_budget_matrix(self):
        from collections import Counter

        for scenario, count in (
            ("normal", 0),
            ("normal", 1),
            ("encoded_tickers", 1),
            ("retrieval_gaps", 2),
            ("scope_retry", 2),
            ("budget", 2),
        ):
            with (
                self.subTest(scenario=scenario, count=count),
                tempfile.TemporaryDirectory() as folder,
            ):
                result, run, calls, searches, error = native_search_run(
                    folder, count=count, scenario=scenario
                )
                self.assertIsNone(error, error)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertEqual(
                    Counter(s["stage"] for s in searches),
                    Counter(discovery=2)
                    if not count
                    else Counter(discovery=2, financial=3, market=2, risk=2),
                )
                if not count:
                    self.assertEqual(result.status, "no_companies_found")
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(len(summary["skipped_tasks"]), 5)
                else:
                    self.assertEqual(len(result.research.discovery.companies), count)
                    self.assertEqual(summary["python_scoring_invocations"], 1)
                    if count == 1:
                        self.assertTrue(
                            any(
                                "Requested 2 companies; approved 1" in x
                                for x in result.research_limitations
                            )
                        )
                activity = (run / "activity.log").read_text()
                if scenario == "retrieval_gaps":
                    self.assertIn("outcome empty", activity)
                    self.assertIn("outcome provider_error", activity)
                    self.assertTrue(
                        any(
                            "nasdaq.com" in s["filters"]["domainFilter"]["include"]
                            for s in searches
                        )
                    )
                if scenario == "budget":
                    self.assertIn("BLOCKED search", activity)
                if scenario == "scope_retry":
                    self.assertEqual(summary["tasks"][1]["guardrail_retries"], 1)

    def test_native_financial_quarantine_matrix_and_independent_scoring(self):
        from decimal import ROUND_HALF_UP, Decimal

        for scenario in (
            "normal",
            "financial_metadata",
            "financial_group",
            "financial_future",
            "financial_evidence",
            "financial_fcf",
            "coverage",
            "unscorable",
        ):
            with (
                self.subTest(scenario=scenario),
                tempfile.TemporaryDirectory() as folder,
            ):
                result, run, calls, searches, error = native_search_run(
                    folder, scenario=scenario
                )
                self.assertIsNone(error, error)
                self.assertEqual(len(searches), 9)
                self.assertEqual(len(calls), 10)
                c = result.research.financial.companies[0]
                if scenario == "normal":
                    scores = result.ranking.company_assessments[0].scores
                    # Independent hand calculation, without importing scoring helpers.
                    self.assertEqual(
                        scores,
                        {
                            "financial_strength": 53.75,
                            "growth_potential": 50.0,
                            "valuation": 66.67,
                            "competitive_advantage": 80.0,
                            "risk_profile": 60.0,
                        },
                    )
                    expected = sum(
                        Decimal(str(scores[k])) * Decimal(w)
                        for k, w in {
                            "financial_strength": "0.30",
                            "growth_potential": "0.25",
                            "valuation": "0.20",
                            "competitive_advantage": "0.15",
                            "risk_profile": "0.10",
                        }.items()
                    ).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                    self.assertEqual(
                        result.ranking.companies[0].weighted_score, float(expected)
                    )
                    self.assertEqual([x.rank for x in result.ranking.companies], [1, 2])
                elif scenario == "financial_metadata":
                    self.assertEqual(
                        [
                            k
                            for k in (f"F{i:02}" for i in range(1, 12))
                            if getattr(c, k).status == "AVAILABLE"
                        ],
                        ["F08", "F09"],
                    )
                elif scenario == "financial_group":
                    self.assertTrue(
                        all(
                            getattr(c, k).value is None
                            for k in ("F01", "F02", "F03", "F04", "F05", "F08", "F09")
                        )
                    )
                    self.assertEqual(c.F10.value, 20.0)
                elif scenario in (
                    "financial_future",
                    "financial_evidence",
                    "financial_fcf",
                ):
                    key = {
                        "financial_future": "F10",
                        "financial_evidence": "F01",
                        "financial_fcf": "F08",
                    }[scenario]
                    self.assertIsNone(getattr(c, key).value)
                    self.assertTrue(
                        getattr(c, key).reason.startswith("Python validation:")
                    )
                else:
                    a, b = result.ranking.company_assessments
                    if scenario == "coverage":
                        self.assertEqual(a.coverage, 75)
                        self.assertEqual(a.weighted_score, 63.28)
                        self.assertNotEqual(a.ranking_group, b.ranking_group)
                        self.assertEqual((a.rank, b.rank), (1, 1))
                    else:
                        self.assertEqual(a.coverage, 55)
                        self.assertIsNone(a.weighted_score)
                        self.assertEqual(a.assessment_status, "UNSCORABLE")
                if scenario.startswith("financial_"):
                    self.assertTrue((run / "research_validation.jsonl").exists())

    def test_native_permanent_failures_narrative_fallback_and_cancellation(self):
        for scenario in (
            "research_failure",
            "ranking_failure",
            "narrative_failure",
            "cancellation",
        ):
            with (
                self.subTest(scenario=scenario),
                tempfile.TemporaryDirectory() as folder,
            ):
                result, run, calls, searches, error = native_search_run(
                    folder, scenario=scenario
                )
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertEqual(len(searches), 9)
                if scenario == "narrative_failure":
                    self.assertIsNone(error, error)
                    self.assertEqual(result.report_mode, "factual_fallback")
                    self.assertEqual(summary["python_scoring_invocations"], 1)
                    self.assertFalse(summary["ai_narrative_available"])
                else:
                    self.assertIsNone(result)
                    self.assertTrue(error)
                    self.assertFalse(summary["final_report_available"])
                    self.assertEqual(
                        summary["outcome"],
                        "interrupted" if scenario == "cancellation" else "failed",
                    )
                    activity = (run / "activity.log").read_text(encoding="utf-8")
                    self.assertIn(
                        f"Handled execution exit: {summary['outcome']}.", activity
                    )
                    if scenario == "research_failure":
                        self.assertFalse(any(c["stage"] == "ranking" for c in calls))
                        self.assertTrue(
                            {"analyze_market", "evaluate_risks"}
                            <= set(summary["approved_outputs"])
                        )

    def test_malformed_status_types_use_native_validation_and_preserve_diagnostics(
        self,
    ):
        from copy import deepcopy
        from datetime import date

        from phase3_native_fixtures import financial_row, parameter
        from qualitative_native_fixtures import native_response

        from projects.stock_picker.models.company import DiscoveryContract
        from projects.stock_picker.models.financial import FinancialContract
        from projects.stock_picker.models.market import MarketContract
        from projects.stock_picker.models.ranking import RankingAnalysis
        from projects.stock_picker.models.risk import RiskContract
        from projects.stock_picker.runtime_context import (
            execution_activity,
            initialize_research_context,
            research_execution_scope,
        )

        today = date(2026, 12, 14)
        unknown = {
            "status": "UNVERIFIED",
            "value": None,
            "reason": "OFFLINE missing information",
            "evidence_ids": [],
        }
        root = {"research_date": str(today), "industry": "Semiconductors"}
        fixtures = [
            (
                DiscoveryContract,
                "D05",
                {
                    **root,
                    "companies": [
                        {
                            f"D{i:02}": parameter(v, ["E001"])
                            for i, v in enumerate(
                                (
                                    "OFFLINE AAA",
                                    "AAA",
                                    "NASDAQ",
                                    "Semiconductors",
                                    "OFFLINE business",
                                    "Industry relevance",
                                ),
                                1,
                            )
                        }
                    ],
                },
            ),
            (
                FinancialContract,
                "F01",
                {**root, "companies": [financial_row("AAA", ["E001"], today)]},
            ),
            (
                MarketContract,
                "M01",
                {
                    **root,
                    "news_days": 30,
                    "companies": [
                        {
                            "ticker": "AAA",
                            **{f"M{i:02}": deepcopy(unknown) for i in range(1, 8)},
                        }
                    ],
                },
            ),
            (
                RiskContract,
                "R01",
                {
                    **root,
                    "companies": [
                        {
                            "ticker": "AAA",
                            **{f"R{i:02}": deepcopy(unknown) for i in range(1, 8)},
                        }
                    ],
                },
            ),
            (
                RankingAnalysis,
                "competitive_advantage",
                {
                    "analysis": "OFFLINE fixture",
                    "companies": [
                        {
                            "ticker": "AAA",
                            "competitive_advantage": parameter(80.0, ["E001"]),
                            "risk_profile": parameter(60.0, ["E002"]),
                        }
                    ],
                },
            ),
        ]
        for cls, key, base in fixtures:
            for status in (None, True, 1, 1.5, [], {}, ["AVAILABLE"], "available"):
                with (
                    self.subTest(model=cls.__name__, status=status),
                    research_execution_scope(),
                ):
                    initialize_research_context(
                        {
                            "industry": "Semiconductors",
                            "current_date": str(today),
                            "company_count": 2,
                            "news_days": 30,
                            "risk_tolerance": "Moderate",
                            "investment_horizon": "Long",
                        }
                    )
                    raw = deepcopy(base)
                    raw["companies"][0][key]["status"] = status
                    notices = []
                    with execution_activity(
                        lambda kind, notices=notices, **data: notices.append(data)
                    ):
                        if cls in (DiscoveryContract, RankingAnalysis):
                            with self.assertRaises(RuntimeError) as rejected:
                                native_response(raw, cls)
                            self.assertNotIn("unhashable type", str(rejected.exception))
                        else:
                            result, _ = native_response(raw, cls)
                            p = getattr(result.companies[0], key)
                            self.assertEqual((p.status, p.value), ("UNVERIFIED", None))
                        self.assertTrue(
                            notices,
                            "Every rejected/quarantined original must be retained",
                        )
                        self.assertTrue(any("original_raw_json" in n for n in notices))

    def test_native_artifact_transient_and_permanent_windows_faults(self):
        from pathlib import Path
        from threading import Lock
        from unittest.mock import patch

        original = Path.replace
        for permanent in (False, True):
            faults = []
            lock = Lock()

            def replace(path, target, permanent=permanent, lock=lock, faults=faults):
                target = Path(target)
                with lock:
                    fail = (permanent and target.name == "05_ranking.json") or (
                        not permanent
                        and target.name == "execution_summary.json"
                        and target.exists()
                        and not faults
                    )
                    if fail:
                        faults.append(str(target))
                        error = PermissionError("OFFLINE Windows sharing fault")
                        error.winerror = 5
                        raise error
                return original(path, target)

            with (
                self.subTest(permanent=permanent),
                tempfile.TemporaryDirectory() as folder,
                patch.object(Path, "replace", replace),
            ):
                result, run, calls, searches, error = native_search_run(folder)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertEqual(len(searches), 9)
                if permanent:
                    self.assertIsNone(result)
                    self.assertTrue(error)
                    self.assertEqual(summary["outcome"], "failed")
                    self.assertFalse(summary["final_report_available"])
                    self.assertFalse(any(c["stage"] == "report" for c in calls))
                else:
                    self.assertIsNone(error, error)
                    self.assertEqual(len(calls), 10)
                    self.assertEqual(summary["outcome"], "succeeded")
                self.assertTrue(faults)
