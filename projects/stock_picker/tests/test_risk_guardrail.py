"""Offline risk guardrail/service tests using synthetic company findings."""

import unittest
from datetime import timedelta

from crewai.tasks.task_output import TaskOutput
from pydantic import HttpUrl
from test_validation import RESEARCH_DATE, create_company, create_result

from projects.stock_picker.guardrails.risk_analysis import risk_analysis_guardrail
from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.risk import (
    CompanyRiskAnalysis,
    RiskAnalysisResult,
    RiskFinding,
)
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.validation import validate_risk_analysis


class TestRiskAnalysisGuardrail(unittest.TestCase):
    def setUp(self):
        """Mirror financial tests: isolated inputs and accepted discovery."""
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.inputs = {
            "industry": "Technology",
            "current_date": RESEARCH_DATE,
            "company_count": 2,
            "news_days": 90,
            "risk_tolerance": "Moderate",
            "investment_horizon": "Long",
        }
        initialize_research_context(self.inputs)
        record_collected_evidence(
            [
                {
                    "url": "https://example.com/risk",
                    "text": "Synthetic collected risk evidence",
                }
            ],
            "risk",
        )
        self.discovery = create_result([create_company("AAA"), create_company("BBB")])
        save_validated_result("find_trending_companies", self.discovery)

    def test_uncollected_and_fabricated_citations_rejected(self):
        result = self.create_risk_result()
        result.companies[0].risks[0].sources[0].url = HttpUrl(
            "https://financial.research/internal"
        )
        passed, feedback = risk_analysis_guardrail(self.create_output(result))
        self.assertFalse(passed)
        self.assertIn("URL was not collected", feedback)
        with self.assertRaises(RuntimeError):
            get_validated_result("evaluate_risks")

    def create_risk(self):
        return RiskFinding(
            title="Synthetic competitive risk",
            category="competitive",
            description="Synthetic rivals may reduce demand.",
            severity="moderate",
            likelihood="moderate",
            potential_impact="Synthetic margins may decline.",
            sources=[
                ResearchSource(
                    title="Synthetic risk evidence",
                    url="https://example.com/risk",
                    published_date=RESEARCH_DATE - timedelta(days=1),
                    evidence="Synthetic competitor announced a substitute product.",
                )
            ],
        )

    def create_risk_company(self, ticker):
        return CompanyRiskAnalysis(
            company_name=f"Synthetic Company {ticker}",
            ticker=ticker,
            overall_risk="moderate",
            assessment_reason="Synthetic evidence supports moderate competitive risk.",
            risks=[self.create_risk()],
        )

    def create_risk_result(self):
        return RiskAnalysisResult(
            research_date=RESEARCH_DATE,
            industry="Technology",
            companies=[self.create_risk_company(t) for t in ("AAA", "BBB")],
        )

    def create_output(self, result, structured=False):
        return TaskOutput(
            description="Evaluate company risks.",
            raw=result.model_dump_json(),
            pydantic=result if structured else None,
            agent="risk_analyst",
        )

    def validate_service(self, result):
        return validate_risk_analysis(
            result=result,
            discovery=self.discovery,
            expected_date=RESEARCH_DATE,
            expected_industry="Technology",
        )

    def assert_not_stored(self):
        with self.assertRaisesRegex(RuntimeError, "No validated result available"):
            get_validated_result("evaluate_risks")

    def assert_rejected(self, result, message):
        """Exercise the service and guardrail even if one accepts invalid data."""
        errors = self.validate_service(result)
        passed, feedback = risk_analysis_guardrail(self.create_output(result))
        self.assertIn(message, "\n".join(errors))
        self.assertFalse(passed)
        self.assertIn(message, feedback)
        self.assert_not_stored()

    def assert_accepted(self, result, structured=False):
        self.assertEqual(self.validate_service(result), [])
        passed, validated = risk_analysis_guardrail(
            self.create_output(result, structured=structured)
        )
        self.assertTrue(passed, validated)
        self.assertIsInstance(validated, RiskAnalysisResult)
        self.assertEqual(validated.model_dump(), result.model_dump())

    def test_valid_raw_json(self):
        self.assert_accepted(self.create_risk_result())

    def test_valid_structured_output(self):
        self.assert_accepted(self.create_risk_result(), structured=True)

    def test_invalid_json(self):
        output = TaskOutput(
            description="Evaluate company risks.",
            raw="not valid JSON",
            agent="risk_analyst",
        )
        passed, feedback = risk_analysis_guardrail(output)
        self.assertFalse(passed)
        self.assertIn("valid risk analysis JSON", feedback)
        self.assert_not_stored()

    def test_duplicate_companies(self):
        result = self.create_risk_result()
        result.companies.append(self.create_risk_company(" aaa "))
        self.assert_rejected(result, "Duplicate")

    def test_unexpected_company(self):
        result = self.create_risk_result()
        result.companies.append(self.create_risk_company("CCC"))
        self.assert_rejected(result, "Unexpected companies: CCC")

    def test_missing_company(self):
        result = self.create_risk_result()
        result.companies.pop()
        self.assert_rejected(result, "Missing companies: BBB")

    def test_incorrect_research_date(self):
        result = self.create_risk_result()
        result.research_date -= timedelta(days=1)
        self.assert_rejected(result, "Research date must be")

    def test_incorrect_industry(self):
        result = self.create_risk_result()
        result.industry = "Healthcare"
        self.assert_rejected(result, "Research industry must be Technology")

    def test_empty_supporting_evidence(self):
        result = self.create_risk_result()
        result.companies[0].risks[0].sources[0].evidence = " \t "
        self.assert_rejected(result, "Source evidence cannot be empty")

    def test_future_dated_source(self):
        result = self.create_risk_result()
        result.companies[0].risks[0].sources[0].published_date = (
            RESEARCH_DATE + timedelta(days=1)
        )
        self.assert_rejected(result, "Future-dated source")

    def test_missing_prerequisite_discovery_result(self):
        initialize_research_context(self.inputs)
        with self.assertRaisesRegex(RuntimeError, "find_trending_companies"):
            risk_analysis_guardrail(self.create_output(self.create_risk_result()))
        self.assert_not_stored()

    def test_validated_result_storage(self):
        result = self.create_risk_result()
        self.assert_accepted(result, structured=True)
        stored = get_validated_result("evaluate_risks")
        self.assertIsInstance(stored, RiskAnalysisResult)
        self.assertEqual(stored.model_dump(), result.model_dump())
        result.companies.clear()
        self.assertEqual(len(get_validated_result("evaluate_risks").companies), 2)

    def test_rejected_result_not_stored(self):
        result = self.create_risk_result()
        result.companies.clear()
        self.assert_rejected(result, "Missing companies")

    def test_rejected_result_does_not_overwrite_accepted_snapshot(self):
        result = self.create_risk_result()
        self.assert_accepted(result)
        accepted = get_validated_result("evaluate_risks").model_dump()
        result.industry = "Healthcare"
        passed, _ = risk_analysis_guardrail(self.create_output(result))
        self.assertFalse(passed)
        self.assertEqual(get_validated_result("evaluate_risks").model_dump(), accepted)

    def test_missing_risk_assessment_explanation(self):
        result = self.create_risk_result()
        result.companies[0].assessment_reason = " \t "
        self.assert_rejected(result, "Risk assessment requires an explanation")

    def test_empty_risk_description(self):
        result = self.create_risk_result()
        result.companies[0].risks[0].description = " \t "
        self.assert_rejected(result, "Risk description cannot be empty")

    def test_empty_potential_impact(self):
        result = self.create_risk_result()
        result.companies[0].risks[0].potential_impact = " \t "
        self.assert_rejected(result, "Potential impact cannot be empty")

    def test_no_risks_without_limitations(self):
        result = self.create_risk_result()
        result.companies[0].risks = []
        self.assert_rejected(result, "Explain why no risks were identified")

    def test_no_risks_with_disclosed_limitations(self):
        result = self.create_risk_result()
        result.companies[0].risks = []
        result.companies[0].limitations = ["Insufficient evidence to identify risks."]
        self.assert_accepted(result)

    def test_no_risks_with_blank_limitations(self):
        result = self.create_risk_result()
        result.companies[0].risks = []
        result.companies[0].limitations = [" \t "]
        self.assert_rejected(result, "Explain why no risks were identified")

    # Industry findings use the same model as company risks. These tests keep
    # evidence/text requirements visible if the service skips that collection.
    def test_industry_risk_empty_evidence(self):
        result = self.create_risk_result()
        risk = self.create_risk()
        risk.sources[0].evidence = " \t "
        result.industry_risks = [risk]
        self.assert_rejected(result, "Source evidence cannot be empty")

    def test_industry_risk_future_dated_source(self):
        result = self.create_risk_result()
        risk = self.create_risk()
        risk.sources[0].published_date = RESEARCH_DATE + timedelta(days=1)
        result.industry_risks = [risk]
        self.assert_rejected(result, "Future-dated source")

    def test_industry_risk_empty_description(self):
        result = self.create_risk_result()
        risk = self.create_risk()
        risk.description = " \t "
        result.industry_risks = [risk]
        self.assert_rejected(result, "Risk description cannot be empty")

    def test_industry_risk_empty_potential_impact(self):
        result = self.create_risk_result()
        risk = self.create_risk()
        risk.potential_impact = " \t "
        result.industry_risks = [risk]
        self.assert_rejected(result, "Potential impact cannot be empty")


if __name__ == "__main__":
    unittest.main()
