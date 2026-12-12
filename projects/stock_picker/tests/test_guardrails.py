"""Offline tests for CrewAI company discovery guardrails."""

import unittest
from datetime import date

from crewai.tasks.task_output import TaskOutput

# Reuse existing synthetic test data.
from test_validation import create_company, create_result

from projects.stock_picker.guardrails.company_discovery import (
    company_discovery_guardrail,
)
from projects.stock_picker.models.company import (
    CompanyDiscoveryResult,
)
from projects.stock_picker.runtime_context import (
    initialize_research_context,
    research_execution_scope,
)


class TestCompanyDiscoveryGuardrail(unittest.TestCase):
    def setUp(self):
        """Initialize an isolated context for each test."""

        scope = research_execution_scope()
        scope.__enter__()

        # unittest guarantees cleanup even if a test fails.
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
        from projects.stock_picker.runtime_context import record_collected_evidence

        record_collected_evidence(
            [
                {
                    "url": "https://example.com/company",
                    "text": "Synthetic collected evidence",
                }
            ],
            "discovery",
        )

    def create_output(self, raw: str) -> TaskOutput:
        """Simulate the output received from a CrewAI agent."""

        return TaskOutput(
            description="Discover relevant companies.",
            raw=raw,
            agent="trending_company_finder",
        )

    def test_valid_raw_json(self):
        result = create_result([create_company()])

        output = self.create_output(result.model_dump_json())

        success, validated = company_discovery_guardrail(output)

        self.assertTrue(success)
        self.assertIsInstance(validated, CompanyDiscoveryResult)

    def test_existing_pydantic_output(self):
        result = create_result([create_company()])

        output = self.create_output(result.model_dump_json())

        output.pydantic = result

        success, _validated = company_discovery_guardrail(output)

        self.assertTrue(success)

    def test_invalid_json(self):
        output = self.create_output("This is not valid JSON.")

        success, feedback = company_discovery_guardrail(output)

        self.assertFalse(success)
        self.assertIn("valid JSON", feedback)

    def test_missing_required_fields(self):
        output = self.create_output("{}")

        success, _feedback = company_discovery_guardrail(output)

        self.assertFalse(success)

    def test_wrong_industry(self):
        result = create_result([create_company()])
        result.industry = "Healthcare"

        output = self.create_output(result.model_dump_json())

        success, feedback = company_discovery_guardrail(output)

        self.assertFalse(success)
        self.assertIn("Technology", feedback)

    def test_company_count_exceeded(self):
        result = create_result(
            [
                create_company("AAA"),
                create_company("BBB"),
                create_company("CCC"),
            ]
        )

        output = self.create_output(result.model_dump_json())

        success, feedback = company_discovery_guardrail(output)

        self.assertFalse(success)
        self.assertIn("no more than 2", feedback)

    def test_duplicate_companies(self):
        result = create_result(
            [
                create_company("AAA"),
                create_company("aaa"),
            ]
        )

        output = self.create_output(result.model_dump_json())

        success, feedback = company_discovery_guardrail(output)

        self.assertFalse(success)
        self.assertIn("Duplicate", feedback)


if __name__ == "__main__":
    unittest.main()
