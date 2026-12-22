"""Synthetic provider dispatch tests; never launch AWS or a model."""

import json
import os
import subprocess
import unittest
from contextvars import copy_context
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    get_research_context,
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


def seed_search_scope(ticker="AAA"):
    """A collected synthetic listing, not training-knowledge candidates."""
    from contract_fixtures import parameter

    from projects.stock_picker.models.company import DiscoveryContract
    from projects.stock_picker.runtime_context import (
        get_research_context,
        record_collected_evidence,
        save_validated_result,
    )

    c = get_research_context()
    key = record_collected_evidence(
        [
            {
                "url": "https://fixture.example/listing",
                "text": f"OFFLINE Fab {ticker} NASDAQ",
                "publishedAt": str(c.current_date),
            }
        ],
        "discovery",
    )[0]["evidence_id"]
    values = (
        "OFFLINE Fab",
        ticker,
        "NASDAQ",
        c.industry,
        "OFFLINE business",
        c.industry,
    )
    model = DiscoveryContract.model_validate(
        {
            "research_date": str(c.current_date),
            "industry": c.industry,
            "companies": [
                {f"D{i:02}": parameter(v, [key]) for i, v in enumerate(values, 1)}
            ],
        }
    )
    save_validated_result("find_trending_companies", model)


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
        seed_search_scope()
        self.run = self.enterContext(
            patch(
                "shared.providers.aws.web_search.subprocess.run",
                return_value=SimpleNamespace(stdout='{"results":[]}'),
            )
        )

    def filters(self):
        args = self.run.call_args.args[0]
        return json.loads(args[args.index("--filters") + 1])

    def test_live_encoded_ticker_array_and_rejected_inputs(self):
        seed_search_scope("NVDA")
        payload = {
            "query": "",
            "company_tickers": '["NVDA"]',
            "intent": "financial_results",
            "source_group": "preferred",
            "purpose": "recent",
            "max_results": 3,
        }
        tool = AWSWebSearchTool(research_stage="financial").to_structured_tool()
        tool.invoke(payload)
        self.run.assert_called_once()
        args = self.run.call_args.args[0]
        self.assertIn("NVDA", args[args.index("--search-query") + 1])

        schema = AWSWebSearchTool(research_stage="financial").args_schema
        for value in (
            '["NVDA"',
            '"NVDA"',
            "123",
            "null",
            "[]",
            [123],
            {"ticker": "NVDA"},
            ("NVDA",),
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                schema.model_validate({**payload, "company_tickers": value})
        # A parsed but unauthorized ticker is still rejected before transport.
        with self.assertRaisesRegex(ValueError, "unexpected=.*ZZZ"):
            tool.invoke({**payload, "company_tickers": '["ZZZ"]'})
        self.run.assert_called_once()

    def test_actual_cli_domains_and_timezone_date_bounds(self):
        research_search("market", company_tickers=["AAA"], intent="recent_news")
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
        research_search(
            "financial", company_tickers=["AAA"], intent="financial_results"
        )
        self.assertNotIn("publishedAfter", self.filters()["publishedDateFilter"])
        research_search("risk", company_tickers=["AAA"], intent="filing_risks")
        self.assertNotIn("publishedAfter", self.filters()["publishedDateFilter"])

    def test_recent_market_window_follows_configured_news_days(self):
        # The 90-day default (or a user's news_days) sets the recent window;
        # Financial and Risk searches keep no lower date bound.
        get_research_context().news_days = 90
        research_search("market", company_tickers=["AAA"], intent="recent_news")
        self.assertEqual(
            self.filters()["publishedDateFilter"]["publishedAfter"],
            "2026-09-12T07:00:00+00:00",
        )

    def test_budget_shared_by_fresh_tools_and_copied_delegation_contexts(self):
        for number in range(2):
            copy_context().run(
                AWSWebSearchTool(research_stage="market").run,
                company_tickers=["AAA"],
                intent="recent_news",
                max_results=number + 1,
            )
        result = AWSWebSearchTool(research_stage="market").run(
            company_tickers=["AAA"], intent="recent_news", max_results=4
        )
        self.assertIn("budget exhausted", result)
        self.assertEqual(self.run.call_count, 2)
        AWSWebSearchTool(research_stage="market").run(
            company_tickers=["AAA"], intent="recent_news", max_results=4
        )
        self.assertEqual(self.run.call_count, 2)

    def test_failed_requests_count_invalid_requests_do_not(self):
        with self.assertRaises(ValueError):
            research_search(
                "market", max_results=0, company_tickers=["AAA"], intent="recent_news"
            )
        self.run.assert_not_called()
        self.run.side_effect = subprocess.CalledProcessError(1, ["aws"])
        for _ in range(2):
            self.assertEqual(
                research_search(
                    "market", company_tickers=["AAA"], intent="recent_news"
                )["search_status"],
                "provider_error",
            )
        self.assertEqual(
            research_search("market", company_tickers=["AAA"], intent="recent_news")[
                "search_status"
            ],
            "budget_exhausted",
        )
        self.assertEqual(self.run.call_count, 2)

    def test_execution_isolation_and_missing_context_fail_closed(self):
        research_search(
            "market", max_results=1, company_tickers=["AAA"], intent="recent_news"
        )
        research_search(
            "market", max_results=2, company_tickers=["AAA"], intent="recent_news"
        )
        with research_execution_scope():
            with self.assertRaises(RuntimeError):
                research_search("market", "No context")
            initialize_research_context(INPUTS)
            seed_search_scope()
            research_search("market", company_tickers=["AAA"], intent="recent_news")
        self.assertEqual(
            research_search(
                "market", max_results=4, company_tickers=["AAA"], intent="recent_news"
            )["search_status"],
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
                AWSWebSearchTool(research_stage="market").run(
                    company_tickers=["AAA"], intent="recent_news"
                ),
            )
        self.run.assert_not_called()
        with patch.dict(
            os.environ, {"STOCK_PICKER_MARKET_DOMAINS": "news.example.org"}
        ):
            research_search("market", company_tickers=["AAA"], intent="recent_news")
            self.assertEqual(
                self.filters()["domainFilter"]["include"],
                ["news.example.org", "example.com"],
            )
