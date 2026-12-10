"""Offline regression checks for runtime-dated research instructions."""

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
        self.assertIn("Do not collect detailed financial metrics", discovery)
        manager = load_jsonc_file(root / "agents" / "research_manager.jsonc")
        self.assertIn("valid JSON object", manager["backstory"])
        self.assertIn("do not delegate or repeat web searches", manager["backstory"])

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
