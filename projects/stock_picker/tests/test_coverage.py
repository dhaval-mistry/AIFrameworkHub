"""Coverage policy and deterministic separate comparison groups."""

import os
import unittest
from unittest.mock import patch

from contract_fixtures import seed_contracts
from test_hybrid_scoring import create_research
from test_ranking_report_guardrails import narrative

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.models.ranking import RankingAnalysis
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import research_execution_scope
from projects.stock_picker.services.contract_scoring import score_research
from projects.stock_picker.services.report_assembly import (
    assemble_report,
    report_markdown,
)


def unavailable(p):
    p.status = "UNAVAILABLE"
    p.value = None
    p.reason = "Synthetic missing evidence"
    p.evidence_ids = []


class TestCoverage(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.judgments = seed_contracts(create_research())
        self.inputs = StockPickerInput.from_approved()
        self.analysis = RankingAnalysis(
            companies=self.judgments, analysis="Synthetic supported expertise"
        )

    def test_complete_tie_breaking_and_unchanged_formulas(self):
        # The legacy worked example omits EPS. Add an explicit synthetic EPS
        # only for this fully available contract case; formulas are unchanged.
        for company in self.inputs.financial.companies:
            company.F09.status = "AVAILABLE"
            company.F09.value = 1.0
            company.F09.evidence_ids = company.F03.evidence_ids
            company.F09.reason = None
        result = score_research(self.inputs, self.analysis)
        self.assertEqual([c.ticker for c in result.companies], ["AAA", "BBB"])
        self.assertEqual([c.weighted_score for c in result.companies], [63.75, 63.75])
        self.assertTrue(
            all(
                c.coverage == 100 and c.assessment_status == "COMPLETE"
                for c in result.companies
            )
        )

    def test_provisional_normalization_and_configurable_threshold(self):
        c = self.inputs.financial.companies[0]
        unavailable(c.F10)
        unavailable(c.F11)
        result = score_research(self.inputs, self.analysis)
        company = next(c for c in result.companies if c.ticker == "AAA")
        self.assertEqual(company.coverage, 80)
        self.assertEqual(company.assessment_status, "PROVISIONAL")
        self.assertEqual(company.weighted_score, 63.44)
        self.assertIn("valuation", company.missing_categories)
        self.assertIn(
            "AAA", score_research(self.inputs, self.analysis, 85).excluded_companies
        )
        with patch.dict(os.environ, {"STOCK_PICKER_MINIMUM_SCORING_COVERAGE": "85"}):
            self.assertEqual(
                StockPickerSettings.from_environment().minimum_scoring_coverage, 85
            )

    def test_same_coverage_different_categories_are_not_ranked_together(self):
        a, b = self.inputs.financial.companies
        unavailable(a.F10)
        unavailable(a.F11)
        unavailable(self.analysis.companies[0].competitive_advantage)
        unavailable(b.F02)
        unavailable(self.analysis.companies[1].risk_profile)
        result = score_research(self.inputs, self.analysis)
        self.assertEqual([c.coverage for c in result.companies], [65, 65])
        self.assertNotEqual(
            result.companies[0].ranking_group, result.companies[1].ranking_group
        )
        self.assertEqual([c.rank for c in result.companies], [1, 1])

    def test_exact_sixty_percent_and_two_quantitative_categories(self):
        c = self.inputs.financial.companies[0]
        unavailable(c.F01)
        unavailable(self.analysis.companies[0].risk_profile)
        result = score_research(self.inputs, self.analysis)
        a = next(c for c in result.companies if c.ticker == "AAA")
        self.assertEqual(a.coverage, 60)
        unavailable(c.F02)
        result = score_research(self.inputs, self.analysis, 0)
        self.assertIn("AAA", result.excluded_companies)
        self.assertIn("two quantitative", " ".join(result.excluded_companies["AAA"]))

    def test_all_unknown_still_assembles_research_article(self):
        for company in self.inputs.financial.companies:
            for i in range(1, 12):
                unavailable(getattr(company, f"F{i:02}"))
        for c in self.analysis.companies:
            unavailable(c.competitive_advantage)
            unavailable(c.risk_profile)
        result = score_research(self.inputs, self.analysis)
        self.assertEqual(result.companies, [])
        self.assertEqual(len(result.company_assessments), 2)
        report = assemble_report(self.inputs, result, narrative())
        self.assertGreaterEqual(len(report.research_limitations), 24)
        self.assertIn("UNSCORABLE", report_markdown(report))
        self.assertEqual(len(report.research.discovery.companies), 2)

    def test_citation_in_qualitative_reason_cannot_bypass_evidence_fields(self):
        self.analysis.companies[
            0
        ].competitive_advantage.reason = "Claim from HTTPS://evil.example/fake"
        with self.assertRaises(ValueError):
            score_research(self.inputs, self.analysis)
        self.analysis.companies[0].competitive_advantage.reason = "Claim from e99999"
        with self.assertRaises(ValueError):
            score_research(self.inputs, self.analysis)

    def test_unverified_market_cannot_support_available_qualitative_score(self):
        company = self.inputs.market.companies[0]
        for field in ("M01", "M02", "M03", "M04", "M05", "M06", "M07"):
            p = getattr(company, field)
            p.status = "UNVERIFIED"
            p.value = None
            p.reason = "Unverified claims"
        with self.assertRaises(ValueError):
            score_research(self.inputs, self.analysis)
