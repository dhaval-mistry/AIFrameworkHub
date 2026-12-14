"""Evidence provenance and atomic registration, entirely offline."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

import test_financial_guardrail as financial_fixtures
from crewai.tasks.task_output import TaskOutput
from legacy_guardrails.financial_research import (
    financial_research_guardrail,
)
from pydantic import HttpUrl
from test_research_search import seed_search_scope
from test_runtime_context import create_inputs
from test_validation import create_company, create_result

from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.financial import FinancialResearchResult
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    get_collected_urls,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    reserve_search,
    resolve_evidence,
    save_validated_result,
    validate_output_evidence,
)


class TestEvidence(unittest.TestCase):
    def setUp(self):
        self.enterContext(research_execution_scope())
        initialize_research_context(create_inputs("Technology"))

    def test_id_resolution_unknown_ids_and_stage_visibility(self):
        record = record_collected_evidence(
            [
                {
                    "url": "https://example.com/actual",
                    "title": "Actual",
                    "text": "Collected evidence",
                    "publishedAt": "2026-12-06",
                }
            ],
            "financial",
        )[0]
        source = ResearchSource(
            evidence_id=record["evidence_id"],
            title="Generated title",
            evidence="Analysis of collected evidence",
        )
        self.assertEqual(str(source.url), record["url"])
        result = create_result([create_company()])
        result.companies[0].sources = [source]
        self.assertTrue(validate_output_evidence(result, "market"))
        self.assertFalse(validate_output_evidence(result, "financial"))
        discovery_record = record_collected_evidence(
            [{"url": record["url"], "text": "Discovery version"}], "discovery"
        )[0]
        discovery = create_result([create_company()])
        discovery.companies[0].sources = [
            ResearchSource(
                evidence_id=discovery_record["evidence_id"],
                title="Discovery",
                evidence="Collected identity",
            )
        ]
        save_validated_result("find_trending_companies", discovery)
        # Same URL does not make an unseen sibling's distinct ID available.
        self.assertTrue(validate_output_evidence(result, "market"))
        self.assertTrue(validate_output_evidence(result, "report"))
        save_validated_result("research_financials", result)
        self.assertFalse(validate_output_evidence(result, "report"))
        with self.assertRaisesRegex(ValueError, "Unknown"):
            ResearchSource(evidence_id="E999", title="Fake", evidence="Fake")
        with self.assertRaisesRegex(ValueError, "do not match"):
            ResearchSource(
                evidence_id=record["evidence_id"],
                url="https://evil.example/fake",
                title="Fake",
                evidence="Fake",
            )
        source.url = HttpUrl("https://example.com/uncollected")
        self.assertTrue(validate_output_evidence(result, "financial"))

    def test_duplicate_results_concurrent_unique_ids_and_isolation(self):
        gate = Barrier(3)

        def collect(stage):
            gate.wait(timeout=5)
            item = {"url": "https://example.com/shared", "text": "Actual evidence"}
            return record_collected_evidence([item, item], stage)

        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [
                executor.submit(copy_context().run, collect, stage)
                for stage in ("financial", "market", "risk")
            ]
            results = [f.result() for f in futures]
        self.assertEqual(len({r[0]["evidence_id"] for r in results}), 3)
        self.assertTrue(
            all(r[0]["evidence_id"] == r[1]["evidence_id"] for r in results)
        )
        with research_execution_scope():
            initialize_research_context(create_inputs("Independent"))
            self.assertEqual(get_collected_urls(), set())
            with self.assertRaises(ValueError):
                resolve_evidence(results[0][0]["evidence_id"])
        self.assertEqual(len(get_collected_urls()), 1)

    def test_unauthorized_provider_domains_empty_results_and_exhaustion(self):
        seed_search_scope()
        env = {
            "STOCK_PICKER_MARKET_DOMAINS": "example.com",
            "STOCK_PICKER_MARKET_PREFERRED_DOMAINS": "",
            "STOCK_PICKER_OFFICIAL_DOMAINS": "",
            "STOCK_PICKER_MARKET_MAX_SEARCHES": "2",
        }
        with (
            patch.dict(os.environ, env),
            patch("shared.providers.aws.web_search.subprocess.run") as run,
        ):
            run.return_value = SimpleNamespace(
                stdout=json.dumps(
                    {
                        "results": [
                            {"url": "https://evil.example/fake", "text": "Untrusted"}
                        ]
                    }
                )
            )
            self.assertEqual(
                research_search(
                    "market",
                    max_results=1,
                    company_tickers=["AAA"],
                    intent="recent_news",
                )["search_status"],
                "filtered",
            )
            self.assertEqual(get_collected_urls(), {"https://fixture.example/listing"})
            run.return_value = SimpleNamespace(stdout='{"results":[]}')
            self.assertEqual(
                research_search(
                    "market",
                    max_results=2,
                    company_tickers=["AAA"],
                    intent="recent_news",
                )["search_status"],
                "empty",
            )
            self.assertEqual(
                research_search(
                    "market",
                    max_results=4,
                    company_tickers=["AAA"],
                    intent="recent_news",
                )["search_status"],
                "budget_exhausted",
            )
            self.assertEqual(run.call_count, 2)

    def test_atomic_budget_across_copied_workers(self):
        gate = Barrier(5)

        def attempt():
            gate.wait(timeout=5)
            try:
                reserve_search("market", 2)
                return True
            except RuntimeError:
                return False

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(copy_context().run, attempt) for _ in range(5)]
            self.assertEqual(sum(f.result() for f in futures), 2)

    def test_uncollected_financial_company_url_rejected(self):
        discovery = create_result([create_company("AAA"), create_company("BBB")])
        save_validated_result("find_trending_companies", discovery)
        result = financial_fixtures.TestFinancialResearchGuardrail().create_financial_result()
        result.companies[0].sources[0].url = HttpUrl(
            "https://www.onsemi.com/company/news-media/press-releases"
        )
        passed, feedback = financial_research_guardrail(
            TaskOutput(
                description="OFFLINE", agent="financial", raw=result.model_dump_json()
            )
        )
        self.assertFalse(passed)
        self.assertIn("URL was not collected", feedback)

    def test_previous_onsemi_saved_failure(self):
        root = Path(
            "outputs/stock_picker/final_live_validation/20261212T144508364229Z_ca8a323066ae"
        )
        if not root.exists():
            self.skipTest("Local historical artifacts are intentionally not committed")
        data = json.loads((root / "execution_config.json").read_text(encoding="utf-8"))
        initialize_research_context(data["research_inputs"])
        from projects.stock_picker.models.company import CompanyDiscoveryResult

        save_validated_result(
            "find_trending_companies",
            CompanyDiscoveryResult.model_validate_json(
                (root / "01_discovery.json").read_text(encoding="utf-8")
            ),
        )
        result = FinancialResearchResult.model_validate_json(
            (root / "02_financial_research.json").read_text(encoding="utf-8")
        )
        passed, feedback = financial_research_guardrail(
            TaskOutput(
                description="Historical offline regression",
                agent="financial",
                raw=result.model_dump_json(),
            )
        )
        self.assertFalse(passed)
        self.assertIn("onsemi.com", feedback)
