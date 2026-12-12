"""Offline tests for the Financial Research guardrail."""

import unittest
from datetime import date

from crewai.tasks.task_output import TaskOutput
from test_validation import create_company, create_result

from projects.stock_picker.guardrails.financial_research import (
    financial_research_guardrail,
)
from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.financial import (
    CompanyFinancials,
    FinancialResearchResult,
)
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
    save_validated_result,
)


class TestFinancialResearchGuardrail(unittest.TestCase):
    def setUp(self):
        """Prepare trusted inputs and previous task results."""

        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

        initialize_research_context(
            {
                "industry": "Technology",
                "current_date": date(2026, 12, 7),
                "company_count": 2,
                "news_days": 90,
                "risk_tolerance": "Moderate",
                "investment_horizon": "Long",
            }
        )

        # Simulate an approved Company Discovery result.
        discovery = create_result(
            [
                create_company("AAA"),
                create_company("BBB"),
            ]
        )

        save_validated_result(
            "find_trending_companies",
            discovery,
        )
        from projects.stock_picker.runtime_context import record_collected_evidence

        record_collected_evidence(
            [
                {
                    "url": "https://example.com/financials",
                    "text": "Synthetic collected evidence",
                }
            ],
            "financial",
        )

    def create_financials(self, ticker):
        """Create synthetic financial data for offline testing."""

        return CompanyFinancials(
            company_name=f"Company {ticker}",
            ticker=ticker,
            fiscal_period="Q3 2026",
            currency="USD",
            period_end_date=date(2026, 9, 30),
            publication_date=date(2026, 10, 25),
            revenue_millions=1000,
            revenue_growth_yoy_pct=15,
            net_income_millions=200,
            total_debt_millions=300,
            cash_and_equivalents_millions=500,
            free_cash_flow_millions=150,
            sources=[
                ResearchSource(
                    title="Sample financial report",
                    url="https://example.com/financials",
                    published_date=date(2026, 10, 25),
                    evidence="Synthetic quarterly financial data.",
                )
            ],
        )

    def create_financial_result(self):
        """Create a valid financial research result."""

        return FinancialResearchResult(
            research_date=date(2026, 12, 7),
            industry="Technology",
            companies=[
                self.create_financials("AAA"),
                self.create_financials("BBB"),
            ],
        )

    def execute_guardrail(self, result):
        """Simulate the TaskOutput provided by CrewAI."""

        output = TaskOutput(
            description="Research company financials",
            expected_output="Financial research JSON",
            raw=result.model_dump_json(),
            agent="financial_researcher",
        )

        return financial_research_guardrail(output)

    def test_valid_financial_research(self):
        passed, result = self.execute_guardrail(self.create_financial_result())

        self.assertTrue(passed)
        self.assertIsInstance(result, FinancialResearchResult)

    def test_unexpected_company(self):
        result = self.create_financial_result()
        result.companies.append(self.create_financials("CCC"))

        passed, error = self.execute_guardrail(result)

        self.assertFalse(passed)
        self.assertIn("Unexpected companies", error)

    def test_missing_company(self):
        result = self.create_financial_result()
        result.companies.pop()

        passed, error = self.execute_guardrail(result)

        self.assertFalse(passed)
        self.assertIn("Missing companies", error)

    def test_future_reporting_date(self):
        result = self.create_financial_result()

        result.companies[0].period_end_date = date(2027, 1, 1)

        passed, error = self.execute_guardrail(result)

        self.assertFalse(passed)
        self.assertIn("future", error)

    def test_invalid_publication_date(self):
        result = self.create_financial_result()

        result.companies[0].publication_date = date(2026, 9, 1)

        passed, error = self.execute_guardrail(result)

        self.assertFalse(passed)
        self.assertIn("cannot precede", error)

    def test_missing_metric_without_explanation(self):
        result = self.create_financial_result()

        result.companies[0].revenue_millions = None

        passed, error = self.execute_guardrail(result)

        self.assertFalse(passed)
        self.assertIn("Explain missing financial metrics", error)

    def test_missing_metric_with_explanation(self):
        result = self.create_financial_result()

        result.companies[0].revenue_millions = None

        result.companies[0].limitations.append("Revenue information was unavailable.")

        passed, _ = self.execute_guardrail(result)

        self.assertTrue(passed)

    def test_validated_result_storage(self):
        passed, _ = self.execute_guardrail(self.create_financial_result())

        self.assertTrue(passed)

        stored = get_validated_result("research_financials")

        self.assertIsInstance(stored, FinancialResearchResult)
        self.assertEqual(len(stored.companies), 2)

    def test_invalid_result_not_stored(self):
        result = self.create_financial_result()
        result.companies.pop()

        passed, _ = self.execute_guardrail(result)

        self.assertFalse(passed)

        with self.assertRaises(RuntimeError):
            get_validated_result("research_financials")


if __name__ == "__main__":
    unittest.main()
