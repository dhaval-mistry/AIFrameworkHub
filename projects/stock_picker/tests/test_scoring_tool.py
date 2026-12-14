"""Offline tests for the hybrid CrewAI scoring adapter."""

import json
import unittest

from contract_fixtures import seed_contracts
from test_hybrid_scoring import create_research

from projects.stock_picker.runtime_context import research_execution_scope
from projects.stock_picker.tools.scoring_tool import StockScoringTool


class TestStockScoringTool(unittest.TestCase):
    def setUp(self):
        scope = research_execution_scope()
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.research = create_research()
        self.judgments = seed_contracts(self.research)

    def test_tool_execution(self):
        output = json.loads(
            StockScoringTool().run(
                companies=self.judgments, analysis="Synthetic analysis"
            )
        )
        self.assertEqual([c["ticker"] for c in output["companies"]], ["AAA", "BBB"])
        self.assertEqual([c["rank"] for c in output["companies"]], [1, 2])
        self.assertEqual(
            [c["weighted_score"] for c in output["companies"]], [63.75, 63.75]
        )
        self.assertEqual(output["excluded_companies"], {})

    def test_invalid_score(self):
        payload = self.judgments[0].model_dump(mode="json")
        payload["competitive_advantage"]["value"] = 110
        with self.assertRaises(ValueError):
            StockScoringTool().run(companies=[payload], analysis="Synthetic analysis")

    def test_duplicate_tickers(self):
        with self.assertRaisesRegex(ValueError, "duplicates="):
            StockScoringTool().run(
                companies=[self.judgments[0]] * 2, analysis="Synthetic analysis"
            )


if __name__ == "__main__":
    unittest.main()
