"""Offline market guardrail/service tests using synthetic research evidence."""

import unittest
from datetime import timedelta

from crewai.tasks.task_output import TaskOutput
from test_validation import RESEARCH_DATE, create_company, create_result

from projects.stock_picker.guardrails.market_analysis import market_analysis_guardrail
from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.market import (
    CompanyMarketAnalysis,
    MarketAnalysisResult,
    MarketDevelopment,
)
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.validation import validate_market_analysis

NEWS_DAYS = 90


class TestMarketAnalysisGuardrail(unittest.TestCase):
    def setUp(self):
        """Mirror financial tests: isolated inputs and accepted discovery."""
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.inputs = {
            "industry": "Technology",
            "current_date": RESEARCH_DATE,
            "company_count": 2,
            "news_days": NEWS_DAYS,
            "risk_tolerance": "Moderate",
            "investment_horizon": "Long",
        }
        initialize_research_context(self.inputs)
        self.discovery = create_result([create_company("AAA"), create_company("BBB")])
        save_validated_result("find_trending_companies", self.discovery)
        from projects.stock_picker.runtime_context import record_collected_evidence

        record_collected_evidence(
            [
                {
                    "url": "https://example.com/market",
                    "text": "Synthetic collected evidence",
                }
            ],
            "market",
        )

    def create_source(self):
        return ResearchSource(
            title="Synthetic market announcement",
            url="https://example.com/market",
            published_date=RESEARCH_DATE - timedelta(days=1),
            evidence="Synthetic company announced a product.",
        )

    def create_market_company(self, ticker):
        return CompanyMarketAnalysis(
            company_name=f"Synthetic Company {ticker}",
            ticker=ticker,
            market_sentiment="mixed",
            competitive_position="Synthetic competitive position.",
            sources=[self.create_source()],
            developments=[
                MarketDevelopment(
                    title="Synthetic product announcement",
                    event_date=RESEARCH_DATE - timedelta(days=1),
                    category="product",
                    summary="Synthetic development.",
                    impact="positive",
                    impact_reason="Synthetic demand opportunity.",
                    sources=[self.create_source()],
                )
            ],
        )

    def create_market_result(self):
        return MarketAnalysisResult(
            research_date=RESEARCH_DATE,
            industry="Technology",
            news_days=NEWS_DAYS,
            industry_outlook="Synthetic industry outlook.",
            companies=[self.create_market_company(t) for t in ("AAA", "BBB")],
        )

    def create_output(self, result, structured=False):
        return TaskOutput(
            description="Analyze market intelligence.",
            raw=result.model_dump_json(),
            pydantic=result if structured else None,
            agent="market_intelligence_analyst",
        )

    def validate_service(self, result):
        return validate_market_analysis(
            result=result,
            discovery=self.discovery,
            expected_date=RESEARCH_DATE,
            expected_industry="Technology",
            expected_news_days=NEWS_DAYS,
        )

    def assert_not_stored(self):
        with self.assertRaisesRegex(RuntimeError, "No validated result available"):
            get_validated_result("analyze_market")

    def assert_rejected(self, result, message):
        """Check both business rules and the real guardrail's storage gate."""
        self.assertIn(message, "\n".join(self.validate_service(result)))
        passed, feedback = market_analysis_guardrail(self.create_output(result))
        self.assertFalse(passed)
        self.assertIn(message, feedback)
        self.assert_not_stored()

    def assert_accepted(self, result, structured=False):
        self.assertEqual(self.validate_service(result), [])
        passed, validated = market_analysis_guardrail(
            self.create_output(result, structured=structured)
        )
        self.assertTrue(passed, validated)
        self.assertIsInstance(validated, MarketAnalysisResult)
        self.assertEqual(validated.model_dump(), result.model_dump())

    def test_valid_raw_json(self):
        self.assert_accepted(self.create_market_result())

    def test_valid_structured_output(self):
        self.assert_accepted(self.create_market_result(), structured=True)

    def test_invalid_json(self):
        output = TaskOutput(
            description="Analyze market intelligence.",
            raw="not valid JSON",
            agent="market_intelligence_analyst",
        )
        passed, feedback = market_analysis_guardrail(output)
        self.assertFalse(passed)
        self.assertIn("valid market analysis JSON", feedback)
        self.assert_not_stored()

    def test_duplicate_companies(self):
        result = self.create_market_result()
        result.companies.append(self.create_market_company(" aaa "))
        self.assert_rejected(result, "Duplicate")

    def test_unexpected_company(self):
        result = self.create_market_result()
        result.companies.append(self.create_market_company("CCC"))
        self.assert_rejected(result, "Unexpected companies: CCC")

    def test_missing_company(self):
        result = self.create_market_result()
        result.companies.pop()
        self.assert_rejected(result, "Missing companies: BBB")

    def test_incorrect_research_date(self):
        result = self.create_market_result()
        result.research_date -= timedelta(days=1)
        self.assert_rejected(result, "Research date must be")

    def test_incorrect_industry(self):
        result = self.create_market_result()
        result.industry = "Healthcare"
        self.assert_rejected(result, "Research industry must be Technology")

    def test_empty_supporting_evidence(self):
        for source_location in ("company", "development"):
            with self.subTest(source_location=source_location):
                result = self.create_market_result()
                company = result.companies[0]
                sources = (
                    company.sources
                    if source_location == "company"
                    else company.developments[0].sources
                )
                sources[0].evidence = " \t "
                self.assert_rejected(result, "Source evidence cannot be empty")

    def test_future_dated_sources(self):
        for source_location in ("company", "development"):
            with self.subTest(source_location=source_location):
                result = self.create_market_result()
                company = result.companies[0]
                sources = (
                    company.sources
                    if source_location == "company"
                    else company.developments[0].sources
                )
                sources[0].published_date = RESEARCH_DATE + timedelta(days=1)
                self.assert_rejected(result, "Future-dated source")

    def test_missing_prerequisite_discovery_result(self):
        # Reinitializing inputs clears accepted results without private state access.
        initialize_research_context(self.inputs)
        with self.assertRaisesRegex(RuntimeError, "find_trending_companies"):
            market_analysis_guardrail(self.create_output(self.create_market_result()))
        self.assert_not_stored()

    def test_validated_result_storage(self):
        result = self.create_market_result()
        self.assert_accepted(result, structured=True)
        stored = get_validated_result("analyze_market")
        self.assertIsInstance(stored, MarketAnalysisResult)
        self.assertEqual(stored.model_dump(), result.model_dump())
        result.companies.clear()
        self.assertEqual(len(get_validated_result("analyze_market").companies), 2)

    def test_rejected_result_not_stored(self):
        result = self.create_market_result()
        result.companies.clear()
        self.assert_rejected(result, "Missing companies")

    def test_rejected_result_does_not_overwrite_accepted_snapshot(self):
        result = self.create_market_result()
        self.assert_accepted(result)
        accepted = get_validated_result("analyze_market").model_dump()
        result.industry = "Healthcare"
        passed, _ = market_analysis_guardrail(self.create_output(result))
        self.assertFalse(passed)
        self.assertEqual(get_validated_result("analyze_market").model_dump(), accepted)

    def test_incorrect_news_lookback(self):
        result = self.create_market_result()
        result.news_days = NEWS_DAYS + 1
        self.assert_rejected(result, "News lookback must be 90 days")

    def test_event_outside_lookback(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = RESEARCH_DATE - timedelta(
            days=NEWS_DAYS + 1
        )
        self.assert_rejected(result, "outside the requested news lookback period")

    def test_future_dated_event(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = RESEARCH_DATE + timedelta(
            days=1
        )
        self.assert_rejected(result, "Event date cannot be in the future")

    def test_missing_event_date_without_limitations(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = None
        self.assert_rejected(result, "Explain the missing event date")

    def test_missing_event_date_with_disclosed_limitations(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = None
        result.companies[0].limitations = ["Announcement event date was unavailable."]
        self.assert_accepted(result)

    def test_missing_event_date_with_blank_limitations(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = None
        result.companies[0].limitations = [" \t "]
        self.assert_rejected(result, "Explain the missing event date")

    def test_event_on_lookback_boundary(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = RESEARCH_DATE - timedelta(
            days=NEWS_DAYS
        )
        self.assert_accepted(result)

    def test_event_on_research_date(self):
        result = self.create_market_result()
        result.companies[0].developments[0].event_date = RESEARCH_DATE
        self.assert_accepted(result)


if __name__ == "__main__":
    unittest.main()
