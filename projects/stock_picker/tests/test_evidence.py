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

from contract_fixtures import migrate
from crewai.tasks.task_output import TaskOutput
from fixture_builders import create_company, create_financial_result, create_result
from test_research_search import seed_search_scope
from test_runtime_context import create_inputs

from projects.stock_picker import runtime_context
from projects.stock_picker.guardrails.financial_research import (
    financial_research_guardrail,
)
from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.research_search import research_search
from projects.stock_picker.runtime_context import (
    get_validated_result,
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
    reserve_search,
    resolve_evidence,
    save_validated_result,
)

FIXTURES = Path(__file__).parent / "fixtures"


def collected_urls():
    """URLs registered in the active execution scope (test-only inspection)."""
    runtime_context.get_research_context()
    _, records, lock = runtime_context._validated_results.get()
    with lock:
        return {record["url"] for record in records.values()}


def quarantine_issues(recorder):
    """Diagnostics a patched ``record_research_validation`` received."""
    return [
        issue
        for call in recorder.call_args_list
        for issue in call.args[2]
        if issue["action"] == "quarantined"
    ]


def financial_output(result, ids):
    """Contract Financial output whose citations use the given URL->ID map."""
    contract = migrate("financial", result, ids)
    return TaskOutput(
        description="OFFLINE", agent="financial", raw=contract.model_dump_json()
    )


class TestEvidence(unittest.TestCase):
    def setUp(self):
        self.enterContext(research_execution_scope())
        initialize_research_context(create_inputs("Technology"))

    def test_source_id_resolution_and_unknown_ids(self):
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
        with self.assertRaisesRegex(ValueError, "Unknown"):
            ResearchSource(evidence_id="E999", title="Fake", evidence="Fake")
        with self.assertRaisesRegex(ValueError, "do not match"):
            ResearchSource(
                evidence_id=record["evidence_id"],
                url="https://evil.example/fake",
                title="Fake",
                evidence="Fake",
            )
        # Stage visibility of IDs is covered by test_research_contracts.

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
            self.assertEqual(collected_urls(), set())
            with self.assertRaises(ValueError):
                resolve_evidence(results[0][0]["evidence_id"])
        self.assertEqual(len(collected_urls()), 1)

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
            self.assertEqual(collected_urls(), {"https://fixture.example/listing"})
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

    def test_financial_citation_without_visible_evidence_is_quarantined(self):
        # Regression for the live onsemi failure: a Financial claim citing a
        # source the Financial stage never collected must not stay AVAILABLE.
        discovery = migrate(
            "discovery", create_result([create_company("AAA"), create_company("BBB")])
        )
        save_validated_result("find_trending_companies", discovery)
        risk_only = record_collected_evidence(
            [{"url": "https://example.com/financials", "text": "Risk-stage copy"}],
            "risk",
        )[0]["evidence_id"]
        with patch.object(runtime_context, "record_research_validation") as recorder:
            passed, output = financial_research_guardrail(
                financial_output(
                    create_financial_result(),
                    {"https://example.com/financials": risk_only},
                )
            )
        self.assertTrue(passed, output)
        cited = [
            p
            for c in output.pydantic.companies
            for p in (c.F01, c.F03, c.F08)
        ]
        self.assertTrue(all(p.status != "AVAILABLE" and p.value is None for p in cited))
        reasons = " ".join(i["reason"] for i in quarantine_issues(recorder))
        self.assertIn("not visible to financial", reasons)
        # Validation alone never publishes approval.
        with self.assertRaises(RuntimeError):
            get_validated_result("research_financials")

    def test_previous_onsemi_saved_failure(self):
        """Replay the sanitized 2026-12-12 run whose Financial cited onsemi.com.

        That run collected no onsemi.com page, so the citation has no evidence
        record at all: every value it supported is quarantined.
        """
        root = FIXTURES / "onsemi_uncollected_citation"
        load = lambda name: json.loads((root / name).read_text(encoding="utf-8"))
        initialize_research_context(load("research_inputs.json"))
        save_validated_result(
            "find_trending_companies", migrate("discovery", load("01_discovery.json"))
        )
        financial = load("02_financial_research.json")
        cited_url = financial["companies"][0]["sources"][0]["url"]
        self.assertIn("onsemi.com", cited_url)
        self.assertNotIn(cited_url, collected_urls())
        with patch.object(runtime_context, "record_research_validation") as recorder:
            passed, output = financial_research_guardrail(
                financial_output(financial, {cited_url: "E99999"})
            )
        self.assertTrue(passed, output)
        company = output.pydantic.companies[0]
        self.assertTrue(
            all(getattr(company, f"F{i:02}").value is None for i in range(1, 12))
        )
        self.assertIn(
            "Unknown collected evidence ID: E99999",
            " ".join(i["reason"] for i in quarantine_issues(recorder)),
        )
