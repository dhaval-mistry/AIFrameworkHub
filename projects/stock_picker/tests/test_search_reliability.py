"""Phase 1 policy proof using synthetic CLI extracts, never live services."""

import json
import os
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch

from contract_fixtures import parameter, seed_contracts
from test_hybrid_scoring import create_research
from test_research_search import INPUTS, seed_search_scope

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.models.company import DiscoveryContract
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    execution_activity,
    get_research_context,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    resolve_evidence,
)
from projects.stock_picker.services.activity import ActivityLog
from projects.stock_picker.services.research_contracts import validate_research
from shared.frameworks.crewai.tools.web_search import AWSWebSearchTool
from shared.settings import WebSearchSettings


class TestSearchReliability(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "RESEARCH_TIMEZONE": "America/Los_Angeles",
                    "WEB_SEARCH_DEFAULT_RESULTS": "3",
                    "WEB_SEARCH_MAX_RESULTS": "10",
                    "STOCK_PICKER_OFFICIAL_DOMAINS": "official.example",
                    "STOCK_PICKER_MARKET_BACKGROUND_MAX_AGE_DAYS": "365",
                    **{
                        f"STOCK_PICKER_{s}_PREFERRED_DOMAINS": "preferred.example"
                        for s in ("DISCOVERY", "FINANCIAL", "MARKET", "RISK")
                    },
                    **{
                        f"STOCK_PICKER_{s}_DOMAINS": "fallback.example"
                        for s in ("DISCOVERY", "FINANCIAL", "MARKET", "RISK")
                    },
                    **{
                        f"STOCK_PICKER_{s}_MAX_SEARCHES": str(n)
                        for s, n in (
                            ("DISCOVERY", 2),
                            ("FINANCIAL", 3),
                            ("MARKET", 2),
                            ("RISK", 2),
                        )
                    },
                },
            )
        )
        self.enterContext(research_execution_scope())
        initialize_research_context(INPUTS)
        seed_search_scope()
        self.cli = self.enterContext(
            patch("shared.providers.aws.web_search.subprocess.run")
        )
        self.respond([])

    def respond(self, items):
        self.cli.return_value = SimpleNamespace(stdout=json.dumps({"results": items}))

    def filters(self):
        command = self.cli.call_args.args[0]
        return json.loads(command[command.index("--filters") + 1])

    def profile(self, **kwargs):
        return research_search(
            "discovery",
            **{"company_tickers": ["AAA"], "intent": "company_profile", **kwargs},
        )

    def listing(self, **kwargs):
        return research_search(
            "discovery",
            **{"company_tickers": ["AAA"], "intent": "exchange_listing", **kwargs},
        )

    def test_preferred_fallback_empty_and_cached_queries_use_same_budget(self):
        first = self.profile()
        self.assertEqual(first["search_status"], "empty")
        self.assertEqual(
            self.filters()["domainFilter"]["include"], ["preferred.example"]
        )
        # The same ticker in any case builds the same query, so it is reused.
        self.assertTrue(self.profile(company_tickers=[" aaa "])["reused"])
        self.assertEqual(self.cli.call_count, 1)
        self.respond(
            [{"url": "https://fallback.example/new", "text": "OFFLINE listing"}]
        )
        found = self.listing(source_group="fallback")
        self.assertEqual(found["search_status"], "ok")
        self.assertEqual(
            self.filters()["domainFilter"]["include"],
            ["fallback.example", "official.example"],
        )
        cached = self.listing(source_group="fallback")
        self.assertEqual(found["results"], cached["results"])
        cached["results"][0]["text"] = "cannot mutate stored evidence"
        self.assertEqual(
            resolve_evidence(found["results"][0]["evidence_id"])["text"],
            "OFFLINE listing",
        )
        self.assertEqual(self.listing()["search_status"], "budget_exhausted")
        self.assertEqual(self.cli.call_count, 2)

    def test_provider_failures_are_not_empty_not_cached_and_consume_budget(self):
        for error in (
            subprocess.TimeoutExpired(["aws"], 60),
            subprocess.CalledProcessError(1, ["aws"], stderr="SECRET STDERR"),
        ):
            self.cli.side_effect = error
            result = self.profile()
            self.assertEqual(result["search_status"], "provider_error")
            self.assertNotIn("SECRET STDERR", json.dumps(result))
        self.assertEqual(self.listing()["search_status"], "budget_exhausted")
        self.assertEqual(self.cli.call_count, 2)

    def test_malformed_provider_payloads_are_reported_as_failures(self):
        for raw in ("broken JSON", '{"results":{}}', '{"results":[{"text":null}]}'):
            with self.subTest(raw=raw), research_execution_scope():
                initialize_research_context(INPUTS)
                seed_search_scope()
                self.cli.return_value = SimpleNamespace(stdout=raw)
                self.assertEqual(
                    research_search(
                        "risk", company_tickers=["AAA"], intent="filing_risks"
                    )["search_status"],
                    "provider_error",
                )

    def test_filtered_results_are_distinct_from_irrelevant_collected_evidence(self):
        self.respond(
            [
                {"url": "https://outside.example/page", "text": "Not permitted"},
                {"url": "https://[broken", "text": "Malformed URL"},
            ]
        )
        self.assertEqual(self.profile()["search_status"], "filtered")
        self.respond(
            [
                {
                    "url": "https://preferred.example/guide",
                    "text": "Generic explanation of public companies",
                }
            ]
        )
        result = self.listing()
        self.assertEqual(result["search_status"], "ok")
        data = self.discovery(
            "Technology",
            "Synthetic Circuits",
            "AAA",
            result["results"][0]["evidence_id"],
        )
        with self.assertRaisesRegex(ValueError, "word for word"):
            validate_research(data, "discovery")

    def discovery(self, industry, name, ticker, evidence):
        values = (
            name,
            ticker,
            "NASDAQ",
            industry,
            "OFFLINE synthetic business",
            f"OFFLINE {industry} relevance",
        )
        return DiscoveryContract.model_validate(
            {
                "research_date": INPUTS["current_date"],
                "industry": industry,
                "companies": [
                    {
                        f"D{i:02}": parameter(v, [evidence])
                        for i, v in enumerate(values, 1)
                    }
                ],
            }
        )

    def test_any_industry_ticker_is_confirmed_from_collected_identity(self):
        # No industry is configured anywhere: D04 comes from the evidence.
        for industry, name, ticker in (
            ("Semiconductors", "OFFLINE New Fab", "NEWF"),
            ("Biotechnology", "OFFLINE Genome Labs", "GENX"),
            ("Banks - Diversified", "OFFLINE Big Bank", "BRK.B"),
        ):
            with self.subTest(industry=industry), research_execution_scope():
                initialize_research_context({**INPUTS, "tickers": [ticker]})
                self.respond(
                    [
                        {
                            "title": "OFFLINE newly listed industry directory",
                            "url": "https://preferred.example/listing",
                            "text": f"New listing: {name} {ticker} NASDAQ {industry}",
                            "publishedAt": INPUTS["current_date"],
                        }
                    ]
                )
                found = json.loads(
                    AWSWebSearchTool(research_stage="discovery").run(
                        company_tickers=[ticker.lower()], intent="company_profile"
                    )
                )
                data = self.discovery(
                    industry, name, ticker, found["results"][0]["evidence_id"]
                )
                validate_research(data, "discovery")
                self.assertEqual(
                    self.cli.call_args.args[0][
                        self.cli.call_args.args[0].index("--search-query") + 1
                    ],
                    f"{ticker} stock quote company profile exchange industry",
                )

    def test_discovery_searches_only_the_requested_ticker(self):
        for kwargs in (
            {"query": "best bank stocks"},
            {"query": "AAA", "company_tickers": ["AAA"], "intent": "company_profile"},
            {"company_tickers": ["BBB"], "intent": "company_profile"},
            {"company_tickers": ["AAA", "AAA"], "intent": "company_profile"},
            {"company_tickers": ["AAA"], "intent": "financial_results"},
            {"company_tickers": ["AAA"]},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                research_search("discovery", **kwargs)
        self.cli.assert_not_called()

    def test_market_background_dispatch_is_configurable_and_policy_keyed(self):
        research_search("market", company_tickers=["AAA"], intent="recent_news")
        self.assertEqual(
            self.filters()["publishedDateFilter"]["publishedAfter"],
            "2026-11-11T08:00:00+00:00",
        )
        research_search(
            "market", company_tickers=["AAA"], intent="competitive_background"
        )
        self.assertEqual(
            self.filters()["publishedDateFilter"]["publishedAfter"],
            "2025-12-11T08:00:00+00:00",
        )
        self.assertEqual(
            self.filters()["publishedDateFilter"]["publishedBefore"],
            "2026-12-12T07:59:59.999999+00:00",
        )
        self.assertEqual(self.cli.call_count, 2)
        with (
            research_execution_scope(),
            patch.dict(
                os.environ, {"STOCK_PICKER_MARKET_BACKGROUND_MAX_AGE_DAYS": "90"}
            ),
        ):
            initialize_research_context(INPUTS)
            seed_search_scope()
            research_search(
                "market", company_tickers=["AAA"], intent="competitive_background"
            )
            self.assertEqual(
                self.filters()["publishedDateFilter"]["publishedAfter"],
                "2026-09-12T07:00:00+00:00",
            )

    def test_freshness_is_parameter_owned_not_search_purpose(self):
        seed_contracts(create_research())
        model = StockPickerInput.from_approved().market
        get_research_context().news_days = 30
        model.news_days = 30
        today = model.research_date
        for days in (30, 31, 365, 366, -1):
            for field in ("M01", "M02", "M03", "M04", "M05", "M06", "M07"):
                with self.subTest(days=days, field=field):
                    key = record_collected_evidence(
                        [
                            {
                                "url": f"https://preferred.example/{field}/{days}",
                                "text": "OFFLINE evidence",
                                "publishedAt": str(today - timedelta(days=days)),
                            }
                        ],
                        "market",
                    )[0]["evidence_id"]
                    changed = model.model_copy(deep=True)
                    p = getattr(changed.companies[0], field)
                    p.evidence_ids = [key]
                    if field == "M02":
                        for event in p.value:
                            event.evidence_ids = [key]
                    allowed = (
                        0 <= days <= (365 if field in {"M03", "M04", "M05"} else 30)
                    )
                    if allowed:
                        validate_research(changed, "market")
                    else:
                        with self.assertRaisesRegex(ValueError, "window|future"):
                            validate_research(changed, "market")

    def test_undated_market_available_is_rejected_but_unknown_is_disclosed(self):
        seed_contracts(create_research())
        model = StockPickerInput.from_approved().market
        key = record_collected_evidence(
            [{"url": "https://preferred.example/undated", "text": "Undated evidence"}],
            "market",
        )[0]["evidence_id"]
        model.companies[0].M03.evidence_ids = [key]
        with self.assertRaisesRegex(ValueError, "publication date"):
            validate_research(model, "market")
        p = model.companies[0].M03
        p.status = "UNVERIFIED"
        p.value = None
        p.reason = "Publication date unavailable; freshness unverified"
        validate_research(model, "market")

    def test_bad_controls_fail_before_dispatch_and_defaults_keep_limits(self):
        self.assertFalse(AWSWebSearchTool().cache_function({}, "provider_error"))
        for kwargs in (
            {"source_group": "anything"},
            {"purpose": "background"},
            {"max_results": 11},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                research_search(
                    "risk", company_tickers=["AAA"], intent="filing_risks", **kwargs
                )
        self.cli.assert_not_called()
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(WebSearchSettings().default_results, 3)
            self.assertEqual(WebSearchSettings().max_results, 10)
        for kwargs in (
            {"market_background_max_age_days": 0},
            {"discovery_preferred_domains": "https://example.com"},
        ):
            with self.assertRaises(ValueError):
                StockPickerSettings(**kwargs)

    def test_reuse_cannot_cross_policy_stage_or_execution(self):
        self.profile()
        research_search(
            "financial", company_tickers=["AAA"], intent="financial_results"
        )
        with research_execution_scope():
            initialize_research_context(INPUTS)
            self.profile()
        self.assertTrue(self.profile()["reused"])
        self.assertEqual(self.cli.call_count, 3)
        with patch.dict(
            os.environ, {"STOCK_PICKER_DISCOVERY_PREFERRED_DOMAINS": "other.example"}
        ):
            self.profile()
        self.assertEqual(self.cli.call_count, 4)
        self.assertEqual(
            self.profile(max_results=10)["search_status"],
            "budget_exhausted",
        )

    def test_readable_outcome_and_reuse_logging(self):
        with tempfile.TemporaryDirectory() as folder:
            log = ActivityLog(Path(folder) / "activity.log", RLock(), lambda text: text)
            with execution_activity(log.notice):
                self.profile()
                self.profile()
            text = (Path(folder) / "activity.log").read_text(encoding="utf-8")
            self.assertIn("Search outcome empty", text)
            self.assertIn("reused=True", text)
            self.assertIn("Retrieval is not research approval", text)
