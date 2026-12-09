
"""Offline tests for the CrewAI scoring tool adapter."""

import json
import unittest

from projects.stock_picker.tools.scoring_tool import (
    StockScoringTool,
)


def create_candidate(ticker: str, score: float) -> dict:
    """Generate synthetic company assessments for testing."""

    return {
        "company_name": f"Test Company {ticker}",
        "ticker": ticker,
        "scores": {
            "financial_strength": score,
            "growth_potential": score,
            "valuation": score,
            "competitive_advantage": score,
            "risk_profile": score,
        },
        "ranking_reason": "Synthetic test data",
    }


class TestStockScoringTool(unittest.TestCase):

    def test_tool_execution(self):
        """Verify the tool invokes the Python scoring service."""

        tool = StockScoringTool()

        result = tool.run(
            companies=[
                create_candidate("AAA", 70),
                create_candidate("BBB", 90),
                create_candidate("CCC", 80),
            ]
        )

        output = json.loads(result)
        companies = output["companies"]

        self.assertEqual(len(companies), 3)

        self.assertEqual(
            [company["ticker"] for company in companies],
            ["BBB", "CCC", "AAA"],
        )

        self.assertEqual(
            [company["weighted_score"] for company in companies],
            [90, 80, 70],
        )

        self.assertEqual(
            [company["rank"] for company in companies],
            [1, 2, 3],
        )

    def test_invalid_score(self):
        """Reject category scores outside the permitted range."""

        tool = StockScoringTool()

        with self.assertRaises(ValueError):
            tool.run(
                companies=[create_candidate("AAA", 110)]
            )

    def test_duplicate_tickers(self):
        """Prevent duplicate companies from being ranked."""

        tool = StockScoringTool()

        with self.assertRaises(ValueError):
            tool.run(
                companies=[
                    create_candidate("AAA", 80),
                    create_candidate("aaa", 90),
                ]
            )


if __name__ == "__main__":
    unittest.main()
