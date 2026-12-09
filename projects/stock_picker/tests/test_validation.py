
"""Offline tests for Stock Picker business validation rules."""

import unittest
from datetime import date, timedelta

from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.company import (
    CompanyCandidate,
    CompanyDiscoveryResult,
)
from projects.stock_picker.services.validation import (
    validate_company_discovery,
)


# Use a fixed date so tests produce consistent results.
RESEARCH_DATE = date(2026, 12, 7)


def create_company(ticker: str = "AAA") -> CompanyCandidate:
    """Create synthetic company data with supporting evidence."""

    return CompanyCandidate(
        company_name=f"Test Company {ticker}",
        ticker=ticker,
        exchange="NASDAQ",
        industry="Technology",
        business_summary="Synthetic technology company.",
        discovery_reason="Synthetic research finding.",
        recent_developments=["New product announcement."],
        sources=[
            ResearchSource(
                title="Synthetic company announcement",
                url="https://example.com/company",
                published_date=RESEARCH_DATE,
                evidence="Company announced a new product.",
            )
        ],
    )


def create_result(
    companies: list[CompanyCandidate],
) -> CompanyDiscoveryResult:
    """Create a structured research result for testing."""

    return CompanyDiscoveryResult(
        research_date=RESEARCH_DATE,
        industry="Technology",
        industry_summary="Synthetic industry research.",
        companies=companies,
    )


class TestCompanyDiscoveryValidation(unittest.TestCase):

    def test_valid_result(self):
        result = create_result([create_company()])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertEqual(errors, [])

    def test_incorrect_research_date(self):
        result = create_result([create_company()])
        result.research_date -= timedelta(days=1)

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("Research date" in error for error in errors)
        )

    def test_company_count_exceeded(self):
        result = create_result([
            create_company("AAA"),
            create_company("BBB"),
        ])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 1
        )

        self.assertTrue(
            any("no more than" in error for error in errors)
        )

    def test_duplicate_tickers(self):
        result = create_result([
            create_company("AAA"),
            create_company("aaa"),
        ])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("Duplicate" in error for error in errors)
        )

    def test_empty_ticker(self):
        result = create_result([create_company(" ")])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("ticker cannot be empty" in error for error in errors)
        )

    def test_empty_evidence(self):
        company = create_company()
        company.sources[0].evidence = " "

        result = create_result([company])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("empty source evidence" in error for error in errors)
        )

    def test_future_dated_source(self):
        company = create_company()

        company.sources[0].published_date = (
            RESEARCH_DATE + timedelta(days=1)
        )

        result = create_result([company])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("future-dated" in error for error in errors)
        )

    def test_empty_result_without_explanation(self):
        result = create_result([])

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertTrue(
            any("Explain why" in error for error in errors)
        )

    def test_empty_result_with_explanation(self):
        result = create_result([])

        result.limitations = [
            "Insufficient reliable research evidence."
        ]

        errors = validate_company_discovery(
            result, RESEARCH_DATE, 5
        )

        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
