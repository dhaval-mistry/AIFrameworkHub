"""Synthetic consistency tests: no agents, recalculated guardrail scores or AWS."""

import unittest
from contextvars import copy_context
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from crewai.tasks.task_output import TaskOutput
from test_hybrid_scoring import create_research, seed_runtime
from test_validation import RESEARCH_DATE

from projects.stock_picker.guardrails.final_report import final_report_guardrail
from projects.stock_picker.guardrails.stock_ranking import stock_ranking_guardrail
from projects.stock_picker.models.ranking import StockRankingResult
from projects.stock_picker.models.report import InvestmentResearchReport
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
    save_scoring_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import (
    validate_final_report,
    validate_stock_ranking,
)
from projects.stock_picker.tools.scoring_tool import (
    APPROVED_RANKING_MESSAGE,
    StockScoringTool,
)


class TestRankingAndReportGuardrails(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.prepare()

    def prepare(self, research=None):
        """Reuse accepted-research fixtures and execute the real Python tool."""
        self.research = research if research is not None else create_research()
        seed_runtime(self.research)
        StockScoringTool().run(companies=self.research[-1])
        self.authoritative = get_validated_result("hybrid_scoring")

    def ranking(self):
        limitations = ["Synthetic research only."]
        if not self.authoritative.companies:
            limitations.append("No eligible companies; see exclusion reasons.")
        return StockRankingResult(
            research_date=RESEARCH_DATE,
            industry="Technology",
            risk_tolerance="Moderate",
            investment_horizon="Long",
            companies=deepcopy(self.authoritative.companies),
            methodology=self.authoritative.methodology,
            excluded_companies=deepcopy(self.authoritative.excluded_companies),
            limitations=limitations,
        )

    def report(self, ranking):
        return InvestmentResearchReport(
            research_date=ranking.research_date,
            industry=ranking.industry,
            risk_tolerance=ranking.risk_tolerance,
            investment_horizon=ranking.investment_horizon,
            executive_summary="Synthetic comparison."
            if ranking.companies
            else "No eligible research candidates.",
            industry_outlook="Synthetic outlook.",
            shortlisted_companies=deepcopy(ranking.companies[:3]),
            research_limitations=[
                *ranking.limitations,
                *(item for c in ranking.companies for item in c.limitations),
            ],
            excluded_companies=deepcopy(ranking.excluded_companies),
            conclusion="Further research required."
            if ranking.companies
            else "No candidates can be recommended.",
        )

    def output(self, result, structured=False):
        return TaskOutput(
            description="Synthetic ranking or report.",
            agent="stock_picker",
            raw=result.model_dump_json(),
            pydantic=result if structured else None,
        )

    def approve_ranking(self):
        ranking = self.ranking()
        passed, feedback = stock_ranking_guardrail(self.output(ranking))
        self.assertTrue(passed, feedback)
        return ranking

    def assert_absent(self, key):
        with self.assertRaisesRegex(RuntimeError, "No validated result available"):
            get_validated_result(key)

    def reject_ranking(self, result, message):
        # Exercise both the framework-independent service and the actual adapter.
        errors = validate_stock_ranking(
            result, self.authoritative, RESEARCH_DATE, "Technology", "Moderate", "Long"
        )
        self.assertIn(message, "\n".join(errors))
        passed, feedback = stock_ranking_guardrail(self.output(result))
        self.assertFalse(passed)
        self.assertIn(message, feedback)
        self.assert_absent("rank_companies")

    def reject_report(self, result, ranking, message):
        errors = validate_final_report(
            result, ranking, RESEARCH_DATE, "Technology", "Moderate", "Long"
        )
        self.assertIn(message, "\n".join(errors))
        passed, feedback = final_report_guardrail(self.output(result))
        self.assertFalse(passed)
        self.assertIn(message, feedback)
        self.assert_absent("generate_final_report")

    def test_copied_tool_result_visible_to_parent_for_nonempty_and_empty_reports(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                research = create_research()
                if empty:
                    research[-1].clear()
                seed_runtime(research)
                copy_context().run(StockScoringTool().run, companies=research[-1])
                self.authoritative = get_validated_result("hybrid_scoring")
                self.assertEqual(bool(self.authoritative.companies), not empty)
                ranking = self.approve_ranking()
                report = self.report(ranking)
                passed, feedback = final_report_guardrail(self.output(report))
                self.assertTrue(passed, feedback)
                self.assertEqual(
                    get_validated_result("generate_final_report").excluded_companies,
                    ranking.excluded_companies,
                )

    def test_valid_ranking_raw_and_structured_is_stored_without_recalculation(self):
        for structured in (False, True):
            with self.subTest(structured=structured):
                self.prepare()
                ranking = self.ranking()
                with patch(
                    "projects.stock_picker.services.scoring.calculate_weighted_score",
                    side_effect=AssertionError("Guardrails must not recalculate"),
                ):
                    passed, result = stock_ranking_guardrail(
                        self.output(ranking, structured)
                    )
                self.assertTrue(passed, result)
                self.assertIsInstance(result, StockRankingResult)
                self.assertEqual(result.companies[0].weighted_score, 63.75)
                result.companies[0].weighted_score = 75
                self.assertEqual(
                    get_validated_result("rank_companies").companies[0].weighted_score,
                    63.75,
                )

    def test_changed_ranking_numbers_assessments_and_limitations_are_rejected(self):
        changes = [
            (
                lambda c: setattr(c, "weighted_score", 75),
                "weighted_score must remain 63.75",
            ),
            (lambda c: setattr(c, "rank", 2), "rank must remain 1"),
            (
                lambda c: setattr(c, "qualitative_assessment", None),
                "qualitative assessments",
            ),
            (lambda c: setattr(c, "score_explanations", {}), "score explanations"),
            (lambda c: setattr(c, "limitations", []), "material limitations"),
        ]
        changes += [
            (lambda c, key=key: setattr(c.scores, key, 0), "Category scores")
            for key in type(self.authoritative.companies[0].scores).model_fields
        ]
        for change, message in changes:
            with self.subTest(message=message, change=change):
                self.prepare()
                ranking = self.ranking()
                change(ranking.companies[0])
                self.reject_ranking(ranking, message)

    def test_ranking_order_duplicate_missing_and_unauthorized_companies(self):
        for kind, message in [
            ("reverse", "order"),
            ("duplicate", "Duplicate"),
            ("missing", "Missing companies"),
            ("unauthorized", "Unexpected companies"),
        ]:
            with self.subTest(kind=kind):
                self.prepare()
                ranking = self.ranking()
                if kind == "reverse":
                    ranking.companies.reverse()
                elif kind == "duplicate":
                    ranking.companies.append(deepcopy(ranking.companies[0]))
                elif kind == "missing":
                    ranking.companies.pop()
                else:
                    ranking.companies[0].ticker = "CCC"
                self.reject_ranking(ranking, message)

    def test_ranking_request_identity_and_methodology(self):
        for field, value, message in [
            ("research_date", RESEARCH_DATE - timedelta(days=1), "Research date"),
            ("industry", "Healthcare", "industry"),
            ("risk_tolerance", "High", "risk_tolerance"),
            ("investment_horizon", "Short", "investment_horizon"),
            ("methodology", "Invented methodology.", "methodology"),
        ]:
            with self.subTest(field=field):
                self.prepare()
                ranking = self.ranking()
                setattr(ranking, field, value)
                self.reject_ranking(ranking, message)

    def test_missing_prerequisites_and_invalid_json_return_actionable_feedback(self):
        ranking = self.ranking()
        initialize_research_context(get_research_context().model_dump())
        passed, feedback = stock_ranking_guardrail(self.output(ranking))
        self.assertFalse(passed)
        self.assertIn("Use Stock Scoring Tool", feedback)
        self.assert_absent("rank_companies")
        passed, feedback = final_report_guardrail(self.output(self.report(ranking)))
        self.assertFalse(passed)
        self.assertIn("Complete rank_companies", feedback)
        self.assert_absent("generate_final_report")
        self.prepare()
        bad = TaskOutput(
            description="Invalid output", agent="stock_picker", raw="not JSON"
        )
        passed, feedback = stock_ranking_guardrail(bad)
        self.assertFalse(passed)
        self.assertIn("StockRankingResult JSON", feedback)
        self.assert_absent("rank_companies")
        self.approve_ranking()
        passed, feedback = final_report_guardrail(bad)
        self.assertFalse(passed)
        self.assertIn("InvestmentResearchReport JSON", feedback)
        self.assert_absent("generate_final_report")

    def test_excluded_companies_and_reasons_cannot_be_lost_or_invented(self):
        research = create_research()
        research[0].companies[1].valuation_date = None
        for kind in ("missing", "reason", "extra"):
            with self.subTest(kind=kind):
                self.prepare(research)
                ranking = self.ranking()
                if kind == "missing":
                    ranking.excluded_companies = {}
                elif kind == "reason":
                    ranking.excluded_companies["BBB"] = ["Invented reason."]
                else:
                    ranking.excluded_companies["CCC"] = ["Not researched."]
                self.reject_ranking(ranking, "exclusion reasons")
                approved = self.approve_ranking()
                report = self.report(approved)
                report.excluded_companies = ranking.excluded_companies
                self.reject_report(report, approved, "exclusion reasons")

    def test_scoring_retries_before_approval_then_preserves_approved_results(self):
        tool = StockScoringTool()
        self.assertFalse(tool.cache_function({}, None))
        # Legitimate pre-approval retries can replace the previous calculation.
        previous_ranking = self.ranking()
        self.research[-1][0].competitive_advantage.score = 90
        tool.run(companies=self.research[-1])
        self.authoritative = get_validated_result("hybrid_scoring")
        self.assertEqual(self.authoritative.companies[0].weighted_score, 65.25)
        passed, _ = stock_ranking_guardrail(self.output(previous_ranking))
        self.assertFalse(passed)  # The earlier 63.75 result is stale before approval.
        ranking = self.approve_ranking()
        passed, _ = final_report_guardrail(self.output(self.report(ranking)))
        self.assertTrue(passed)
        latest = get_validated_result("hybrid_scoring")
        invalid = self.research[-1][0].model_dump(mode="json")
        invalid["risk_profile"]["score"] = 200
        with self.assertRaises(ValueError):
            tool.run(companies=[invalid])
        self.assertEqual(get_validated_result("hybrid_scoring"), latest)
        self.assertEqual(get_validated_result("rank_companies"), ranking)
        # Upstream changes still invalidate all dependent approvals and reopen scoring.
        save_validated_result("analyze_market", self.research[1])
        for key in ("hybrid_scoring", "rank_companies", "generate_final_report"):
            self.assert_absent(key)
        with self.assertRaises(ValueError):
            tool.run(companies=[invalid])
        self.assert_absent("hybrid_scoring")
        # Market replacement also invalidates Risk; complete that prerequisite.
        save_validated_result("evaluate_risks", self.research[2])
        tool.run(companies=self.research[-1])
        self.assertEqual(get_validated_result("hybrid_scoring"), latest)

    def test_report_time_scoring_preserves_empty_and_nonempty_rankings(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                research = create_research()
                if empty:
                    research[-1].clear()
                self.prepare(research)
                ranking = self.approve_ranking()
                original = get_validated_result("hybrid_scoring")
                with patch(
                    "projects.stock_picker.tools.scoring_tool.rank_hybrid_companies"
                ) as calculate:
                    for _ in range(2):
                        self.assertEqual(
                            StockScoringTool().run(companies=[]),
                            APPROVED_RANKING_MESSAGE,
                        )
                    calculate.assert_not_called()
                # A late result from a copied worker must also be refused.
                replacement = original.model_copy(deep=True)
                replacement.excluded_companies = {"AAA": ["Must not replace approval"]}
                self.assertFalse(copy_context().run(save_scoring_result, replacement))
                self.assertEqual(get_validated_result("hybrid_scoring"), original)
                self.assertEqual(get_validated_result("rank_companies"), ranking)
                passed, feedback = final_report_guardrail(
                    self.output(self.report(ranking))
                )
                self.assertTrue(passed, feedback)

    def test_ranking_approved_during_calculation_blocks_late_save(self):
        original = get_validated_result("hybrid_scoring")

        def approve_while_calculating(*args):
            self.approve_ranking()
            return original.model_copy(
                update={"excluded_companies": {"AAA": ["Late result"]}}
            )

        with patch(
            "projects.stock_picker.tools.scoring_tool.rank_hybrid_companies",
            side_effect=approve_while_calculating,
        ):
            self.assertEqual(
                StockScoringTool().run(companies=self.research[-1]),
                APPROVED_RANKING_MESSAGE,
            )
        self.assertEqual(get_validated_result("hybrid_scoring"), original)
        self.assertEqual(
            get_validated_result("rank_companies").companies, original.companies
        )

    def test_valid_final_report_raw_and_structured_is_stored(self):
        for structured in (False, True):
            with self.subTest(structured=structured):
                self.prepare()
                ranking = self.approve_ranking()
                report = self.report(ranking)
                passed, result = final_report_guardrail(self.output(report, structured))
                self.assertTrue(passed, result)
                self.assertIsInstance(result, InvestmentResearchReport)
                self.assertEqual(result.shortlisted_companies[0].weighted_score, 63.75)
                result.shortlisted_companies.clear()
                self.assertEqual(
                    len(
                        get_validated_result(
                            "generate_final_report"
                        ).shortlisted_companies
                    ),
                    2,
                )

    def test_report_changed_scores_ranks_order_duplicates_and_unauthorized_tickers(
        self,
    ):
        for kind, message in [
            ("score", "Category scores"),
            ("total", "weighted_score"),
            ("rank", "rank must remain"),
            ("order", "Shortlist order"),
            ("duplicate", "Duplicate"),
            ("unauthorized", "Unauthorized"),
        ]:
            with self.subTest(kind=kind):
                self.prepare()
                ranking = self.approve_ranking()
                report = self.report(ranking)
                if kind == "score":
                    report.shortlisted_companies[0].scores.valuation = 0
                elif kind == "total":
                    report.shortlisted_companies[0].weighted_score = 75
                elif kind == "rank":
                    report.shortlisted_companies[0].rank = 2
                elif kind == "order":
                    report.shortlisted_companies.reverse()
                elif kind == "duplicate":
                    report.shortlisted_companies[1] = deepcopy(
                        report.shortlisted_companies[0]
                    )
                else:
                    report.shortlisted_companies[0].ticker = "CCC"
                self.reject_report(report, ranking, message)

    def test_report_metadata_and_shortlist_cap(self):
        for field, value, message in [
            ("research_date", RESEARCH_DATE - timedelta(days=1), "Research date"),
            ("industry", "Healthcare", "industry"),
            ("risk_tolerance", "High", "risk_tolerance"),
            ("investment_horizon", "Short", "investment_horizon"),
        ]:
            with self.subTest(field=field):
                self.prepare()
                ranking = self.approve_ranking()
                report = self.report(ranking)
                setattr(report, field, value)
                self.reject_report(report, ranking, message)
        self.prepare()
        ranking = self.approve_ranking()
        report = self.report(ranking)
        payload = report.model_dump(mode="json")
        payload["shortlisted_companies"] = payload["shortlisted_companies"] * 2
        import json

        output = TaskOutput(
            description="Oversized report",
            agent="stock_picker",
            raw=json.dumps(payload),
        )
        passed, feedback = final_report_guardrail(output)
        self.assertFalse(passed)
        self.assertIn("InvestmentResearchReport JSON", feedback)
        self.assert_absent("generate_final_report")

    def test_report_preserves_material_limitations_even_for_unshortlisted_companies(
        self,
    ):
        research = create_research()
        research[0].companies[1].limitations.append(
            "Synthetic second-company uncertainty."
        )
        self.prepare(research)
        ranking = self.approve_ranking()
        report = self.report(ranking)
        report.shortlisted_companies = report.shortlisted_companies[:1]
        passed, _ = final_report_guardrail(self.output(report))
        self.assertTrue(passed)
        # Clear the previous accepted report through a fresh accepted ranking.
        ranking = self.approve_ranking()
        report = self.report(ranking)
        report.research_limitations.remove("Synthetic second-company uncertainty.")
        self.reject_report(report, ranking, "material limitations")

    def test_all_excluded_rankings_produce_explained_empty_reports(self):
        unauthorized = deepcopy(self.authoritative.companies[0])
        research = create_research()
        for company in research[0].companies:
            company.valuation_date = None
        self.prepare(research)
        ranking = self.approve_ranking()
        self.assertEqual(ranking.companies, [])
        self.assertEqual(set(ranking.excluded_companies), {"AAA", "BBB"})
        report = self.report(ranking)
        passed, result = final_report_guardrail(self.output(report))
        self.assertTrue(passed, result)
        self.assertEqual(result.shortlisted_companies, [])
        ranking = self.approve_ranking()
        report = self.report(ranking)
        report.shortlisted_companies = [unauthorized]
        self.reject_report(report, ranking, "Unauthorized")
        report = self.report(ranking)
        report.research_limitations = []
        self.reject_report(report, ranking, "empty shortlist")


if __name__ == "__main__":
    unittest.main()
