"""Offline regression checks for runtime-dated research instructions."""

import unittest
from pathlib import Path

from crewai.project.json_loader import load_jsonc_file


class TestTaskInstructions(unittest.TestCase):
    def test_tasks_use_runtime_date_and_financials_require_latest_available_period(
        self,
    ):
        crew = load_jsonc_file(Path(__file__).resolve().parents[1] / "crew.jsonc")
        inputs = {
            "current_date": "2026-12-07",
            "industry": "Technology",
            "company_count": 2,
            "news_days": 90,
            "risk_tolerance": "Moderate",
            "investment_horizon": "Long",
        }
        for task in crew["tasks"]:
            with self.subTest(task=task["name"]):
                self.assertIn("{current_date}", task["description"])
                rendered = task["description"].format(**inputs)
                self.assertIn(inputs["current_date"], rendered)
                self.assertNotIn("{current_date}", rendered)
        financials = next(
            t for t in crew["tasks"] if t["name"] == "research_financials"
        )
        self.assertIn("latest available reporting period", financials["description"])
        self.assertIn(
            "published on or before {current_date}", financials["description"]
        )
        self.assertIn("cannot be verified", financials["description"])


if __name__ == "__main__":
    unittest.main()
