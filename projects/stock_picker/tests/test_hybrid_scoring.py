"""Small synthetic regression set for educational hybrid scoring."""

import unittest
from copy import deepcopy

from contract_fixtures import seed_contracts
from fixture_builders import (
    RESEARCH_DATE,
    create_financial_result,
    create_market_result,
    create_risk_result,
)
from pydantic import HttpUrl, ValidationError

from projects.stock_picker.models.ranking import (
    CompanyQualitativeAssessment,
    RankingAnalysis,
)
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import (
    get_validated_result,
    research_execution_scope,
)
from projects.stock_picker.services.contract_scoring import score_research
from projects.stock_picker.services.hybrid_scoring import (
    QuantitativeRules,
    calculate_quantitative_scores,
)
from projects.stock_picker.tools.scoring_tool import ScoringToolInput, StockScoringTool


def create_research():
    """Synthetic research for two companies with company-specific evidence.

    The qualitative assessments use the older URL-based shape; use
    ``contract_fixtures.seed_contracts`` to obtain approved contract snapshots
    and evidence-ID judgments from this tuple.
    """
    financials = create_financial_result()
    market = create_market_result()
    risks = create_risk_result()
    assessments = []
    for finance, market_company, risk_company in zip(
        financials.companies, market.companies, risks.companies
    ):
        finance.net_income_millions = 100
        finance.free_cash_flow_millions = 100
        finance.operating_margin_pct = 25
        finance.gross_margin_pct = 60
        finance.revenue_growth_yoy_pct = 10
        finance.pe_ratio = 25
        finance.forward_pe_ratio = 16
        finance.valuation_date = RESEARCH_DATE
        market_url = HttpUrl(f"https://example.com/{finance.ticker}/market")
        risk_url = HttpUrl(f"https://example.com/{finance.ticker}/risk")
        market_company.sources[0].url = market_url
        risk_company.risks[0].sources[0].url = risk_url
        assessments.append(
            CompanyQualitativeAssessment(
                ticker=finance.ticker,
                competitive_advantage={
                    "score": 80,
                    "explanation": "Supported synthetic differentiation.",
                    "evidence_urls": [market_url],
                    "limitations": ["Durability uncertain."],
                },
                risk_profile={
                    "score": 60,
                    "explanation": "Manageable synthetic competitive risks.",
                    "evidence_urls": [risk_url],
                    "limitations": [],
                },
            )
        )
    return financials, market, risks, assessments


def contract_scoring_inputs(research=None):
    """Seed approved contracts in the active scope and return scoring inputs."""
    judgments = seed_contracts(research or create_research())
    return StockPickerInput.from_approved(), RankingAnalysis(
        companies=judgments, analysis="Synthetic supported expertise"
    )


class TestHybridScoring(unittest.TestCase):
    def test_worked_quantitative_and_weighted_example(self):
        with research_execution_scope():
            inputs, analysis = contract_scoring_inputs()
            company = score_research(inputs, analysis).companies[0]
        self.assertEqual(company.scores["financial_strength"], 67.5)
        self.assertEqual(company.scores["growth_potential"], 50)
        self.assertEqual(company.scores["valuation"], 65)
        self.assertEqual(company.weighted_score, 63.75)
        self.assertIn(
            "net margin 10.00%", company.score_explanations["financial_strength"]
        )

    def test_missing_data_is_not_zero_and_minimum_strength_is_required(self):
        finance = create_research()[0].companies[0]
        finance.revenue_growth_yoy_pct = None
        finance.cash_and_equivalents_millions = None
        scores = calculate_quantitative_scores(finance)
        self.assertIsNone(scores.growth_potential)
        self.assertEqual(
            scores.financial_strength, 66.67
        )  # Three available components.
        self.assertTrue(scores.exclusion_reasons)
        self.assertTrue(any("balance" in text for text in scores.limitations))
        finance.net_income_millions = None
        finance.free_cash_flow_millions = None
        self.assertIsNone(calculate_quantitative_scores(finance).financial_strength)

    def test_valuation_rejects_invalid_multiples_and_loss_making_earnings(self):
        for value in (None, 0, -5, float("nan"), float("inf")):
            with self.subTest(pe=value):
                finance = create_research()[0].companies[0]
                finance.pe_ratio = value
                finance.forward_pe_ratio = value
                self.assertIsNone(calculate_quantitative_scores(finance).valuation)
        finance = create_research()[0].companies[0]
        finance.net_income_millions = -100
        finance.forward_pe_ratio = None
        self.assertIsNone(calculate_quantitative_scores(finance).valuation)
        finance.forward_pe_ratio = 16
        scores = calculate_quantitative_scores(finance)
        self.assertEqual(
            scores.valuation, 80
        )  # Positive forward forecasts are separate.
        self.assertTrue(any("forecasts" in text for text in scores.limitations))

    def test_score_boundaries_zero_denominators_and_configuration(self):
        for sign, expected in ((1, 100), (-1, 0)):
            finance = create_research()[0].companies[0]
            finance.net_income_millions = sign * 10000
            finance.free_cash_flow_millions = sign * 10000
            finance.cash_and_equivalents_millions = 10000 if sign > 0 else 0
            finance.total_debt_millions = 0 if sign > 0 else 10000
            finance.operating_margin_pct = sign * 1000
            finance.gross_margin_pct = sign * 1000
            finance.revenue_growth_yoy_pct = sign * 1000
            scores = calculate_quantitative_scores(finance)
            self.assertEqual(scores.financial_strength, expected)
            self.assertEqual(scores.growth_potential, expected)
        for revenue in (None, 0, -1, float("nan"), float("inf")):
            finance = create_research()[0].companies[0]
            finance.revenue_millions = revenue
            self.assertIsNone(calculate_quantitative_scores(finance).financial_strength)
        finance = create_research()[0].companies[0]
        custom = QuantitativeRules(growth_ceiling_pct=10)
        self.assertEqual(
            calculate_quantitative_scores(finance, custom).growth_potential, 100
        )
        with self.assertRaises(ValueError):
            QuantitativeRules(growth_ceiling_pct=-10)

    def test_determinism_no_mutation_and_existing_tie_policy(self):
        research = create_research()
        with research_execution_scope():
            inputs, analysis = contract_scoring_inputs(research)
            snapshot = (inputs.model_dump(), analysis.model_dump())
            first = score_research(inputs, analysis)
            second = score_research(inputs, analysis)
            self.assertEqual(first, second)
            self.assertEqual((inputs.model_dump(), analysis.model_dump()), snapshot)
        # Equal scores in one comparison group fall back to ticker order.
        self.assertEqual([c.ticker for c in first.companies], ["AAA", "BBB"])
        self.assertEqual([c.rank for c in first.companies], [1, 2])
        # Ratio-based scores must be invariant to a common monetary scale.
        finance = deepcopy(research[0].companies[0])
        for field in (
            "revenue_millions",
            "net_income_millions",
            "free_cash_flow_millions",
            "total_debt_millions",
            "cash_and_equivalents_millions",
        ):
            setattr(finance, field, getattr(finance, field) * 1e305)
        self.assertEqual(
            calculate_quantitative_scores(finance).financial_strength, 67.5
        )

    def test_eligibility_discloses_insufficient_and_rejects_omitted_companies(self):
        research = create_research()
        for company in research[0].companies:
            company.revenue_millions = None
            company.revenue_growth_yoy_pct = None
        with research_execution_scope():
            inputs, analysis = contract_scoring_inputs(research)
            result = score_research(inputs, analysis)
            self.assertEqual(result.companies, [])
            # Unscorable companies stay visible with reasons, never a zero score.
            self.assertEqual(set(result.excluded_companies), {"AAA", "BBB"})
            self.assertEqual(len(result.company_assessments), 2)
            self.assertIsNone(result.company_assessments[0].weighted_score)
            # Omitting a judgment fails closed instead of silently ranking fewer.
            analysis.companies.pop()
            with self.assertRaisesRegex(ValueError, "company scope mismatch"):
                score_research(inputs, analysis)

    def test_qualitative_evidence_is_bound_to_the_same_company(self):
        with research_execution_scope():
            inputs, analysis = contract_scoring_inputs()
            # Another company's approved source is not evidence for this one.
            aaa, bbb = analysis.companies
            aaa.competitive_advantage.evidence_ids = list(
                bbb.competitive_advantage.evidence_ids
            )
            with self.assertRaisesRegex(ValueError, "must cite its approved research"):
                score_research(inputs, analysis)

    def test_llm_overrides_and_unsupported_qualitative_inputs_are_rejected(self):
        assessment = create_research()[-1][0].model_dump(mode="json")
        for field in (
            "scores",
            "financial_strength",
            "weighted_score",
            "rank",
            "revenue_millions",
        ):
            with self.subTest(field=field):
                payload = {**assessment, field: 100}
                # CrewAI wraps args-schema ValidationError as ValueError.
                with self.assertRaises(ValueError):
                    StockScoringTool().run(companies=[payload])
        with self.assertRaises(ValidationError):
            ScoringToolInput.model_validate(
                {"companies": [assessment], "financials": {}}
            )
        for field, value in (
            ("score", -1),
            ("score", 101),
            ("score", float("nan")),
            ("score", True),
            ("explanation", " "),
            ("evidence_urls", []),
        ):
            with self.subTest(field=field, value=value):
                payload = deepcopy(assessment)
                payload["risk_profile"][field] = value
                with self.assertRaises(ValidationError):
                    CompanyQualitativeAssessment.model_validate(payload)

    def test_tool_uses_stored_snapshots_and_requires_prerequisites(self):
        from contract_fixtures import seed_contracts

        research = create_research()
        with research_execution_scope():
            with self.assertRaises(RuntimeError):
                StockScoringTool()._run([])
            judgments = seed_contracts(research)
            research[0].companies[0].revenue_millions = 1
            StockScoringTool().run(companies=judgments, analysis="Synthetic analysis")
            stored = get_validated_result("hybrid_scoring")
            self.assertEqual(stored.companies[0].weighted_score, 63.75)
            self.assertEqual(stored.companies[0].scores["financial_strength"], 67.5)


if __name__ == "__main__":
    unittest.main()
