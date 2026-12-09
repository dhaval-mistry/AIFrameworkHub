
"""Offline unit tests for deterministic scoring and ranking."""

import unittest

from projects.stock_picker.models.ranking import (
    RankedCompany,
    ScoreBreakdown,
)

from projects.stock_picker.services.scoring import (
    calculate_weighted_score,
    rank_companies,
)


def create_company(
    ticker: str,
    score: float,
) -> RankedCompany:
    """Create synthetic company data for testing."""

    return RankedCompany(
        company_name=f"Test Company {ticker}",
        ticker=ticker,
        rank=1,
        scores=ScoreBreakdown(
            financial_strength=score,
            growth_potential=score,
            valuation=score,
            competitive_advantage=score,
            risk_profile=score,
        ),
        weighted_score=0,
        ranking_reason="Synthetic test data",
    )


class TestScoring(unittest.TestCase):

    def test_weighted_score(self):
        scores = ScoreBreakdown(
            financial_strength=80,
            growth_potential=90,
            valuation=60,
            competitive_advantage=85,
            risk_profile=70,
        )

        self.assertEqual(
            calculate_weighted_score(scores),
            78.25,
        )

    def test_maximum_score(self):
        company = create_company("AAA", 100)

        self.assertEqual(
            calculate_weighted_score(company.scores),
            100,
        )

    def test_minimum_score(self):
        company = create_company("AAA", 0)

        self.assertEqual(
            calculate_weighted_score(company.scores),
            0,
        )

    def test_ranking(self):
        companies = [
            create_company("AAA", 70),
            create_company("BBB", 90),
            create_company("CCC", 80),
        ]

        ranked = rank_companies(companies)

        self.assertEqual(
            [company.ticker for company in ranked],
            ["BBB", "CCC", "AAA"],
        )

        self.assertEqual(
            [company.rank for company in ranked],
            [1, 2, 3],
        )

    def test_equal_scores(self):
        companies = [
            create_company("BBB", 80),
            create_company("AAA", 80),
        ]

        ranked = rank_companies(companies)

        self.assertEqual(ranked[0].ticker, "AAA")

    def test_empty_list(self):
        self.assertEqual(rank_companies([]), [])

    def test_duplicate_tickers(self):
        with self.assertRaises(ValueError):
            rank_companies([
                create_company("AAA", 80),
                create_company("aaa", 90),
            ])

    def test_original_objects_unchanged(self):
        company = create_company("AAA", 80)

        ranked = rank_companies([company])

        self.assertEqual(company.weighted_score, 0)
        self.assertEqual(ranked[0].weighted_score, 80)


if __name__ == "__main__":
    unittest.main()
