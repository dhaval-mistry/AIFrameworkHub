"""Active v2 boundaries reject structural overrides; Python assembles authority."""

import json
import unittest

from contract_fixtures import seed_contracts
from crewai.tasks.task_output import TaskOutput
from test_hybrid_scoring import create_research

from projects.stock_picker.guardrails.final_report import (
    final_report_guardrail as report_guard,
)
from projects.stock_picker.guardrails.stock_ranking import (
    stock_ranking_guardrail as ranking_guard,
)
from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.models.report import ReportNarrative
from projects.stock_picker.runtime_context import (
    get_validated_result,
    publish_task_result,
    research_execution_scope,
)
from projects.stock_picker.tools.scoring_tool import (
    APPROVED_RANKING_MESSAGE,
    StockScoringTool,
)


def narrative():
    return ReportNarrative(
        executive_summary="Synthetic research",
        industry_outlook="Unknown outlook",
        financial_analysis="Use approved values only",
        market_analysis="Synthetic market",
        risk_analysis="Unknown is not high risk",
        expert_conclusion="More evidence may be needed",
        evidence_ids=[],
    )


def output(model):
    return TaskOutput(
        description="Offline fixed contract",
        agent="stock_picker",
        raw=model.model_dump_json(),
    )


class TestRankingAndReportGuardrails(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.judgments = seed_contracts(create_research())
        self.analysis = RankingAnalysis(
            companies=self.judgments, analysis="Synthetic supported expertise"
        )

    def approve(self):
        ok, feedback = ranking_guard(output(self.analysis))
        self.assertTrue(ok, str(feedback))
        publish_task_result("rank_companies", feedback.pydantic)  # Simulated successful task completion.
        return get_validated_result("rank_companies")

    def test_python_assembly_and_report_store_without_model_conversion(self):
        ranking = self.approve()
        ok, feedback = report_guard(output(narrative()))
        self.assertTrue(ok, str(feedback))
        publish_task_result("generate_final_report", feedback.pydantic)
        report = get_validated_result("generate_final_report")
        self.assertEqual(report.ranking.model_dump(), ranking.model_dump())
        self.assertIsNotNone(feedback.pydantic)
        self.assertEqual(report.ranking.companies[0].weighted_score, 63.75)

    def test_extra_scores_exclusions_and_sources_cannot_enter_llm_contract(self):
        for guard, model in (
            (ranking_guard, self.analysis),
            (report_guard, narrative()),
        ):
            for key in (
                "scores",
                "weighted_score",
                "rank",
                "excluded_companies",
                "research_limitations",
                "sources",
            ):
                with self.subTest(key=key, guard=guard):
                    data = model.model_dump()
                    data[key] = []
                    ok, _ = guard(
                        TaskOutput(
                            description="Synthetic malicious override",
                            agent="stock_picker",
                            raw=json.dumps(data),
                        )
                    )
                    self.assertFalse(ok)

    def test_missing_prerequisites_and_invalid_json(self):
        ok, _ = report_guard(output(narrative()))
        self.assertFalse(ok)
        ok, _ = ranking_guard(
            TaskOutput(description="Invalid JSON", agent="stock_picker", raw="not JSON")
        )
        self.assertFalse(ok)

    def test_unauthorized_evidence_and_urls_rejected(self):
        self.approve()
        for values in (
            {"evidence_ids": ["E99999"]},
            {"executive_summary": "Unsupported https://evil.example/fake"},
            {"expert_conclusion": "Claim from E99999"},
            {"expert_conclusion": "Claim from e99999"},
            {"executive_summary": "Unsupported HTTPS://evil.example/fake"},
        ):
            data = narrative().model_copy(update=values)
            self.assertFalse(report_guard(output(data))[0])

    def test_ranking_duplicate_unexpected_companies_and_unapproved_evidence(self):
        for companies in ([self.judgments[0]] * 2, [self.judgments[0]]):
            self.assertFalse(
                ranking_guard(
                    output(self.analysis.model_copy(update={"companies": companies}))
                )[0]
            )
        wrong = self.analysis.model_copy(deep=True)
        wrong.companies[0].risk_profile.evidence_ids = ["E99999"]
        self.assertFalse(ranking_guard(output(wrong))[0])

    def test_scoring_retries_before_and_protection_after_approval(self):
        tool = StockScoringTool()
        tool._run(self.judgments)
        revised = [j.model_copy(deep=True) for j in self.judgments]
        revised[0].competitive_advantage.value = 70
        tool._run(revised)
        self.assertNotEqual(
            next(
                c
                for c in get_validated_result("hybrid_scoring").companies
                if c.ticker == "AAA"
            ).weighted_score,
            63.75,
        )
        ranking = self.approve()
        before = get_validated_result("hybrid_scoring").model_dump()
        self.assertEqual(tool._run([]), APPROVED_RANKING_MESSAGE)
        self.assertEqual(get_validated_result("hybrid_scoring").model_dump(), before)
        self.assertEqual(
            get_validated_result("rank_companies").model_dump(), ranking.model_dump()
        )

    def test_late_scoring_save_cannot_invalidate_ranking(self):
        from projects.stock_picker.runtime_context import save_scoring_result

        ranking = self.approve()
        self.assertFalse(save_scoring_result(ranking))
        self.assertEqual(
            get_validated_result("rank_companies").model_dump(), ranking.model_dump()
        )
