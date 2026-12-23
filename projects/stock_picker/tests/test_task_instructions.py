"""Offline regression checks for runtime-dated research instructions."""

import json
import unittest
from pathlib import Path

from crewai.project.json_loader import load_jsonc_file


class TestTaskInstructions(unittest.TestCase):
    def test_structured_answers_and_discovery_scope_are_explicit(self):
        root = Path(__file__).resolve().parents[1]
        crew = load_jsonc_file(root / "crew.jsonc")
        for task in crew["tasks"]:
            for field in ("description", "expected_output"):
                with self.subTest(task=task["name"], field=field):
                    text = task[field]
                    for phrase in (
                        "valid JSON object",
                        "output_pydantic schema",
                        "introductory text",
                        "Markdown fences",
                        "closing commentary",
                    ):
                        self.assertIn(phrase, text)
            self.assertIn("format-only retry", task["description"])
        discovery = crew["tasks"][0]["description"]
        self.assertIn("configured search-result default", discovery)
        # Discovery confirms the user's ticker; it never picks companies.
        for phrase in (
            "Do not perform detailed Financial, Market or Risk research",
            "never look for, add or substitute other companies",
            "{tickers}",
            "word for word",
        ):
            self.assertIn(phrase, discovery)
        self.assertNotIn("{industry}", json.dumps(crew))
        self.assertNotIn("manager_agent", crew)
        self.assertEqual(crew["process"], "sequential")

    def test_tasks_use_runtime_date_and_financials_require_latest_available_period(
        self,
    ):
        crew = load_jsonc_file(Path(__file__).resolve().parents[1] / "crew.jsonc")
        inputs = {
            "current_date": "2026-12-07",
            "tickers": ["AAA", "BBB"],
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
        # Recency is a preference: an older latest report is still used, and
        # quote-page valuations need an as-of date (Live Test #3 F10/F11 gap).
        for phrase in ("180 days", "age alone never makes data unavailable", "as-of date"):
            self.assertIn(phrase, financials["description"])
        risks = next(t for t in crew["tasks"] if t["name"] == "evaluate_risks")
        for phrase in ("365 days", "R01 must contain it", "Current or Historical"):
            self.assertIn(phrase, risks["description"])


if __name__ == "__main__":
    unittest.main()
