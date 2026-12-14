"""Phase 2C uses actual native tasks/Bedrock parsing with mocked AWS transport."""

import json
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch

from contract_fixtures import seed_contracts
from qualitative_native_fixtures import native_response
from test_hybrid_scoring import create_research
from test_phase2a import native_scope_run
from test_ranking_report_guardrails import narrative, output

from projects.stock_picker.guardrails.stock_ranking import stock_ranking_guardrail
from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.models.report import AssembledReport
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import (
    get_validated_result,
    publish_task_result,
    research_execution_scope,
)
from projects.stock_picker.services.artifacts import archive_run
from projects.stock_picker.services.report_assembly import (
    assemble_report,
    report_markdown,
)


def bad_judgment(title, raw):
    if title == "RankingAnalysis":
        raw["companies"][0]["competitive_advantage"]["value"] = 120
    return raw


def unauthorized_narrative(title, raw):
    if title == "ReportNarrative":
        raw["evidence_ids"] = ["E999999"]
    return raw


class TestPhase2C(unittest.TestCase):
    def test_native_qualitative_quarantine_keeps_valid_category_and_rejects_laundering(
        self,
    ):
        with research_execution_scope():
            judgments = seed_contracts(create_research())
            raw = RankingAnalysis(
                companies=judgments, analysis="OFFLINE fixture"
            ).model_dump(mode="json")
            raw["companies"][0]["competitive_advantage"]["value"] = 120
            original = deepcopy(raw)
            prepared, _ = native_response(raw)
            self.assertIsNone(prepared.companies[0].competitive_advantage.value)
            self.assertEqual(
                prepared.companies[0].risk_profile.model_dump(mode="json"),
                raw["companies"][0]["risk_profile"],
            )
            self.assertEqual(raw, original)
            ok, candidate = stock_ranking_guardrail(output(prepared))
            self.assertTrue(ok)
            with self.assertRaises(RuntimeError):
                get_validated_result("rank_companies")
            publish_task_result("rank_companies", candidate.pydantic)
            self.assertIsNone(
                candidate.pydantic.company_assessments[0].scores[
                    "competitive_advantage"
                ]
            )
        for contamination in ("id", "url"):
            with self.subTest(contamination=contamination), research_execution_scope():
                judgments = seed_contracts(create_research())
                raw = RankingAnalysis(
                    companies=judgments, analysis="OFFLINE fixture"
                ).model_dump(mode="json")
                p = raw["companies"][0]["competitive_advantage"]
                p["value"] = 120
                if contamination == "id":
                    p["evidence_ids"] = ["E999999"]
                else:
                    p["reason"] = "Claim https://unauthorized.example/fake"
                result, _ = native_response(raw)
                with patch(
                    "projects.stock_picker.tools.scoring_tool.StockScoringTool._run"
                ) as scoring:
                    self.assertFalse(stock_ranking_guardrail(output(result))[0])
                    scoring.assert_not_called()

    def test_native_success_quarantine_and_fallback_scenarios(self):
        for scenario in ("normal", "quarantine", "provider", "schema", "guard"):

            def invalid_schema(title, raw):
                if title == "ReportNarrative":
                    raw["executive_summary"] = []
                return raw

            kwargs = {
                "quarantine": {"transform": bad_judgment},
                "provider": {"provider_failure": "ReportNarrative"},
                "schema": {"transform": invalid_schema},
                "guard": {"transform": unauthorized_narrative},
            }.get(scenario, {})
            with (
                self.subTest(scenario=scenario),
                tempfile.TemporaryDirectory() as folder,
            ):
                result, run, calls, error = native_scope_run(folder, 2, **kwargs)
                self.assertIsNone(error)
                self.assertIsNotNone(result)
                summary = json.loads((run / "execution_summary.json").read_text())
                fallback = scenario in {"provider", "schema", "guard"}
                self.assertEqual(
                    result.report_mode,
                    "factual_fallback" if fallback else "ai_narrative",
                )
                self.assertEqual(
                    summary["outcome"],
                    "completed_with_factual_fallback" if fallback else "succeeded",
                )
                self.assertEqual(summary["python_scoring_invocations"], 1)
                self.assertEqual(
                    sum(c["schema"] == "RankingAnalysis" for c in calls), 1
                )
                self.assertEqual(summary["ai_narrative_available"], not fallback)
                self.assertEqual(
                    "generate_final_report" in summary["approved_outputs"], not fallback
                )
                self.assertEqual(summary["factual_fallback_generated"], fallback)
                self.assertTrue(summary["final_report_available"])
                self.assertEqual(
                    result.ranking.model_dump(mode="json"),
                    json.loads((run / "05_ranking.json").read_text()),
                )
                for field, file in (
                    ("discovery", "01_discovery.json"),
                    ("financial", "02_financial_research.json"),
                    ("market", "03_market_intelligence.json"),
                    ("risk", "04_risk_analysis.json"),
                ):
                    self.assertEqual(
                        getattr(result.research, field).model_dump(mode="json"),
                        json.loads((run / file).read_text()),
                    )
                if fallback:
                    self.assertIsNone(result.narrative)
                    self.assertIn(
                        "unavailable", (run / "06_final_report.md").read_text()
                    )
                    self.assertIn("generate_final_report", summary["failed_tasks"])
                    self.assertIn(
                        "FACTUAL FALLBACK", (run / "activity.log").read_text()
                    )
                    if scenario == "guard":
                        self.assertEqual(
                            sum(c["schema"] == "ReportNarrative" for c in calls),
                            summary["tasks"][-1]["guardrail_retries"] + 1,
                        )
                else:
                    self.assertEqual(len(calls), 6)
                from zipfile import ZipFile

                with ZipFile(archive_run(run)) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(
                        json.loads(z.read("MANIFEST.json"))["unavailable"], []
                    )

    def test_research_ranking_and_callback_failures_never_fallback(self):
        for failure in (
            "research_financials",
            "rank_companies",
            "generate_final_report",
        ):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                result, run, calls, error = native_scope_run(
                    folder, 2, callback_failure=failure
                )
                self.assertIsNone(result)
                self.assertIn("callback failure", error)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertFalse(summary["final_report_available"])
                self.assertFalse(summary["factual_fallback_generated"])
                self.assertNotIn(failure, summary["approved_outputs"])
                self.assertFalse((run / "06_final_report.json").exists())
        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(
                folder, 2, provider_failure="RankingAnalysis"
            )
            self.assertIsNone(result)
            self.assertTrue(error)
            self.assertFalse(any(c["schema"] == "ReportNarrative" for c in calls))
            self.assertFalse((run / "06_final_report.json").exists())

    def test_fallback_storage_and_assembly_failures_remain_technical(self):
        for target in (
            "projects.stock_picker.services.artifacts.RunArtifacts.save_factual_report",
            "projects.stock_picker.services.report_assembly.assemble_report",
        ):
            with (
                self.subTest(target=target),
                tempfile.TemporaryDirectory() as folder,
                patch(
                    target, side_effect=OSError("OFFLINE persistence/assembly failure")
                ),
            ):
                result, run, _calls, error = native_scope_run(
                    folder, 2, provider_failure="ReportNarrative"
                )
                self.assertIsNone(result)
                self.assertTrue(error)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertEqual(summary["outcome"], "failed")
                self.assertFalse(summary["final_report_available"])

    def test_fallback_schema_and_factual_preservation(self):
        with research_execution_scope():
            judgments = seed_contracts(create_research())
            ok, candidate = stock_ranking_guardrail(
                output(RankingAnalysis(companies=judgments, analysis="OFFLINE fixture"))
            )
            self.assertTrue(ok)
            publish_task_result("rank_companies", candidate.pydantic)
            inputs = StockPickerInput.from_approved()
            ranking = get_validated_result("rank_companies")
            report = assemble_report(
                inputs, ranking, None, narrative_failure="native_retries_exhausted"
            )
            normal = assemble_report(inputs, ranking, narrative())
            self.assertEqual(report.sources, normal.sources)
            self.assertEqual(report.research_limitations, normal.research_limitations)
            self.assertEqual(report.research, inputs)
            self.assertEqual(report.ranking, ranking)
            self.assertIn(
                "AI-generated expert commentary is unavailable", report_markdown(report)
            )
            raw = report.model_dump()
            raw["report_mode"] = "ai_narrative"
            with self.assertRaises(ValueError):
                AssembledReport.model_validate(raw)

    def test_unsaved_fallback_and_unscorable_ranking(self):
        import io
        from contextlib import redirect_stdout

        with (
            tempfile.TemporaryDirectory() as folder,
            redirect_stdout(io.StringIO()) as console,
        ):
            result, run, calls, error = native_scope_run(
                folder, 2, transform=unauthorized_narrative, save_outputs=False
            )
            self.assertIsNone(error)
            self.assertIsNone(run)
            self.assertEqual(result.report_mode, "factual_fallback")
            self.assertIn(
                '"outcome": "completed_with_factual_fallback"', console.getvalue()
            )

        def unscorable(title, raw):
            prefix = {
                "FinancialContract": "F",
                "MarketContract": "M",
                "RiskContract": "R",
            }.get(title)
            if prefix:
                for row in raw["companies"]:
                    for key in list(row):
                        if key.startswith(prefix):
                            row[key] = None
            if title == "RankingAnalysis":
                for row in raw["companies"]:
                    for key in ("competitive_advantage", "risk_profile"):
                        row[key] = {
                            "status": "UNVERIFIED",
                            "value": None,
                            "evidence_ids": [],
                            "reason": "OFFLINE fixture: no usable research.",
                        }
            return unauthorized_narrative(title, raw)

        with tempfile.TemporaryDirectory() as folder:
            result, run, calls, error = native_scope_run(
                folder, 2, transform=unscorable
            )
            self.assertIsNone(error)
            self.assertEqual(result.report_mode, "factual_fallback")
            self.assertGreaterEqual(len(calls), 6)
            self.assertEqual(result.ranking.companies, [])
            self.assertTrue(
                all(c.coverage == 0 for c in result.ranking.company_assessments)
            )

    def test_unknown_errors_configuration_cancellation_and_publication_are_not_fallback(
        self,
    ):
        for code, outcome in (
            ("PythonError", "failed"),
            ("ValidationException", "failed"),
            ("KeyboardInterrupt", "interrupted"),
        ):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as folder:
                result, run, calls, error = native_scope_run(
                    folder,
                    2,
                    provider_failure="ReportNarrative",
                    provider_error_code=code,
                )
                self.assertIsNone(result)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertTrue(any(c["schema"] == "ReportNarrative" for c in calls))
                self.assertEqual(summary["outcome"], outcome)
                self.assertFalse(summary["final_report_available"])
        from projects.stock_picker.services.artifacts import RunArtifacts

        original = RunArtifacts.write_json
        for filename in ("05_ranking.json", "06_final_report.json"):

            def fail(store, name, value, filename=filename):
                if name == filename:
                    raise OSError("OFFLINE publication error")
                return original(store, name, value)

            with (
                self.subTest(filename=filename),
                tempfile.TemporaryDirectory() as folder,
                patch.object(RunArtifacts, "write_json", fail),
            ):
                result, run, _calls, error = native_scope_run(folder, 2)
                self.assertIsNone(result)
                self.assertTrue(error)
                summary = json.loads((run / "execution_summary.json").read_text())
                self.assertFalse(summary["final_report_available"])
                self.assertFalse(summary["factual_fallback_generated"])
