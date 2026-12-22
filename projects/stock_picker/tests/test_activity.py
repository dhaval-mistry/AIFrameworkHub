"""Readable logging tests with synthetic events; no providers."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import RLock
from zipfile import ZipFile

from test_artifacts import INPUTS

from projects.stock_picker.services.activity import ActivityLog
from projects.stock_picker.services.artifacts import RunArtifacts, archive_run, redact


class TestActivity(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.log = ActivityLog(self.root / "activity.log", RLock(), redact)

    def test_concurrent_agents_and_collected_vs_rejected_urls(self):
        def worker(stage):
            self.log.event(
                {
                    "event_id": stage + "1",
                    "type": "agent_execution_started",
                    "timestamp": "2026-12-12T00:00:00+00:00",
                    "task_id": stage,
                    "task_name": stage,
                    "agent_role": stage,
                }
            )
            self.log.notice(
                "collected",
                stage=stage,
                evidence_id="E001",
                url="https://example.com/full/path",
                title="Collected title",
            )
            self.log.notice(
                "rejected",
                stage=stage,
                url="https://evil.example/full/path",
                reason="Domain not approved",
            )
            self.log.event(
                {
                    "event_id": stage + "2",
                    "type": "agent_execution_completed",
                    "timestamp": "2026-12-12T00:00:01+00:00",
                    "task_id": stage,
                    "task_name": stage,
                    "agent_role": stage,
                }
            )

        with ThreadPoolExecutor(max_workers=3) as executor:
            list(executor.map(worker, ["financial", "market", "risk"]))
        text = self.log.path.read_text(encoding="utf-8")
        self.assertEqual(text.count("Agent execution started"), 3)
        self.assertEqual(text.count("Agent execution completed"), 3)
        self.assertIn("COLLECTED E001", text)
        self.assertIn("https://evil.example/full/path", text)
        self.assertNotIn("CITED", text)

    def test_tokens_deduplicate_missing_usage_and_cost_labels(self):
        event = {
            "event_id": "1",
            "call_id": "call1",
            "type": "llm_call_completed",
            "task_name": "market",
            "agent_role": "analyst",
            "timestamp": "2026-12-12T00:00:00+00:00",
            "usage": {"inputTokens": 100, "outputTokens": 20},
        }
        self.log.event(event)
        self.log.event(dict(event, event_id="2"))
        self.log.event(dict(event, event_id="3", call_id="call2", usage=None))
        self.assertIn("LLM call call1", self.log.path.read_text(encoding="utf-8"))
        self.log.finish("failed", {}, "Synthetic error")
        self.assertEqual(
            (self.log.calls, self.log.input_tokens, self.log.output_tokens),
            (2, 100, 20),
        )
        text = self.log.path.read_text(encoding="utf-8")
        self.assertIn("unavailable", text)
        self.assertIn("ESTIMATED USD", text)
        self.assertIn("total 120", text)

    def test_waiting_approvals_scores_rankings_and_success_summary(self):
        from fixture_builders import create_company, create_result

        self.log.snapshot(
            "find_trending_companies", create_result([create_company()]), ()
        )
        for stage in ("research_financials", "analyze_market", "evaluate_risks"):
            self.log.snapshot(stage, create_result([]), ())
        from test_hybrid_scoring import create_research

        from projects.stock_picker.runtime_context import (
            get_validated_result,
            research_execution_scope,
        )
        from projects.stock_picker.tools.scoring_tool import StockScoringTool

        with research_execution_scope():
            research = create_research()
            from contract_fixtures import seed_contracts

            judgments = seed_contracts(research)
            StockScoringTool().run(companies=judgments, analysis="Synthetic analysis")
            self.log.snapshot(
                "rank_companies", get_validated_result("hybrid_scoring"), ()
            )
        self.log.finish("succeeded", {"generate_final_report": True}, None)
        text = self.log.path.read_text(encoding="utf-8")
        self.assertIn("WAITING", text)
        self.assertIn("barrier satisfied", text)
        self.assertIn("weighted score 63.75", text)
        self.assertIn("rank 1", text)
        self.assertIn("succeeded", text)

    def test_log_preserved_in_sanitized_zip_for_failure(self):
        store = RunArtifacts(self.root, {}, INPUTS)
        store.activity.write("Synthetic partial activity")
        store.outcome = "failed"
        store.failure = "Synthetic failure"
        store.summary(None)
        store.activity.finish(store.outcome, store.approved, store.failure)
        with ZipFile(archive_run(store.path)) as bundle:
            self.assertIn("activity.log", bundle.namelist())
            self.assertIn(b"Synthetic partial activity", bundle.read("activity.log"))
            self.assertEqual(
                json.loads(bundle.read("MANIFEST.json"))["outcome"], "failed"
            )
