"""Synthetic provider dispatch tests; never launch AWS or a model."""

import json
import os
import subprocess
import unittest
from contextvars import copy_context
from types import SimpleNamespace
from unittest.mock import patch

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    initialize_research_context,
    research_execution_scope,
)
from shared.frameworks.crewai.tools.web_search import AWSWebSearchTool

INPUTS = {
    "industry": "Technology",
    "current_date": "2026-12-11",
    "company_count": 1,
    "news_days": 30,
    "risk_tolerance": "Moderate",
    "investment_horizon": "Long",
}


class TestResearchSearch(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "RESEARCH_TIMEZONE": "America/Los_Angeles",
                    "STOCK_PICKER_MARKET_MAX_SEARCHES": "2",
                    "STOCK_PICKER_OFFICIAL_DOMAINS": "example.com",
                    "STOCK_PICKER_MARKET_PREFERRED_DOMAINS": "",
                    "STOCK_PICKER_MARKET_DOMAINS": "reuters.com,bloomberg.com,cnbc.com",
                    "STOCK_PICKER_FINANCIAL_PREFERRED_DOMAINS": "",
                },
            )
        )
        self.enterContext(research_execution_scope())
        initialize_research_context(INPUTS)
        self.run = self.enterContext(
            patch(
                "shared.providers.aws.web_search.subprocess.run",
                return_value=SimpleNamespace(stdout='{"results":[]}'),
            )
        )

    def filters(self):
        args = self.run.call_args.args[0]
        return json.loads(args[args.index("--filters") + 1])

    def test_actual_cli_domains_and_timezone_date_bounds(self):
        research_search("market", "Synthetic news")
        self.assertEqual(self.run.call_args.kwargs["env"]["AWS_MAX_ATTEMPTS"], "1")
        f = self.filters()
        self.assertEqual(
            f["domainFilter"]["include"],
            ["reuters.com", "bloomberg.com", "cnbc.com", "example.com"],
        )
        self.assertEqual(
            f["publishedDateFilter"],
            {
                "publishedAfter": "2026-11-11T08:00:00+00:00",
                "publishedBefore": "2026-12-12T07:59:59.999999+00:00",
            },
        )
        research_search("financial", "Synthetic earnings")
        self.assertNotIn("publishedAfter", self.filters()["publishedDateFilter"])

    def test_budget_shared_by_fresh_tools_and_copied_delegation_contexts(self):
        for number in range(2):
            copy_context().run(
                AWSWebSearchTool(research_stage="market").run,
                query=f"Synthetic evidence {number}",
            )
        result = AWSWebSearchTool(research_stage="market").run(query="Retry question")
        self.assertIn("budget exhausted", result)
        self.assertEqual(self.run.call_count, 2)
        AWSWebSearchTool(research_stage="market").run(query="Repeated retry")
        self.assertEqual(self.run.call_count, 2)

    def test_failed_requests_count_invalid_requests_do_not(self):
        with self.assertRaises(ValueError):
            research_search("market", "", 0)
        self.run.assert_not_called()
        self.run.side_effect = subprocess.CalledProcessError(1, ["aws"])
        for _ in range(2):
            self.assertEqual(
                research_search("market", "Synthetic failed request")["search_status"],
                "provider_error",
            )
        self.assertEqual(
            research_search("market", "Retry")["search_status"], "budget_exhausted"
        )
        self.assertEqual(self.run.call_count, 2)

    def test_execution_isolation_and_missing_context_fail_closed(self):
        research_search("market", "One")
        research_search("market", "Two")
        with research_execution_scope():
            with self.assertRaises(RuntimeError):
                research_search("market", "No context")
            initialize_research_context(INPUTS)
            research_search("market", "Independent run")
        self.assertEqual(
            research_search("market", "Original run")["search_status"],
            "budget_exhausted",
        )
        self.assertEqual(self.run.call_count, 3)

    def test_invalid_configuration_and_unapproved_stages(self):
        for values in [
            {"discovery_max_searches": -1},
            {"market_domains": ""},
            {"market_domains": ", ,"},
            {"official_domains": "https://example.com"},
            {"risk_domains": "*.gov"},
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                StockPickerSettings(**values)
        with self.assertRaisesRegex(RuntimeError, "not permitted"):
            research_search("manager", "Bypass")
        self.assertIn(
            "configured research stage",
            AWSWebSearchTool().run(query="Unconfigured bypass"),
        )
        self.run.assert_not_called()

    def test_zero_budget_and_environment_domains(self):
        with patch.dict(os.environ, {"STOCK_PICKER_MARKET_MAX_SEARCHES": "0"}):
            self.assertIn(
                "budget exhausted",
                AWSWebSearchTool(research_stage="market").run(query="Blocked"),
            )
        self.run.assert_not_called()
        with patch.dict(
            os.environ, {"STOCK_PICKER_MARKET_DOMAINS": "news.example.org"}
        ):
            research_search("market", "Approved custom source")
            self.assertEqual(
                self.filters()["domainFilter"]["include"],
                ["news.example.org", "example.com"],
            )
