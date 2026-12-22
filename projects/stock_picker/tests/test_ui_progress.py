"""Offline tests for reading progress from a run folder.

Synthetic folders cover the edge cases; the real end-to-end check lives in
test_ui_integration.py, which reads folders the real service wrote.
"""

import json
import tempfile
import unittest
from pathlib import Path

from projects.stock_picker.ui.progress import read_events, read_progress

START = "2026-12-22T10:00:00+00:00"


def _event(kind, task=None, seconds=0, **extra):
    record = {"type": kind, "timestamp": f"2026-12-22T10:00:{seconds:02d}+00:00"}
    if task:
        record["task_name"] = task
    return {**record, **extra}


class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def write(self, events, summary=None, tail=""):
        text = "".join(json.dumps(e) + "\n" for e in events) + tail
        (self.folder / "events.jsonl").write_text(text, encoding="utf-8")
        (self.folder / "execution_summary.json").write_text(
            json.dumps(summary or {"started_at": START}), encoding="utf-8"
        )

    def test_no_folder_yet(self):
        progress = read_progress(None)
        self.assertFalse(progress.found)
        self.assertEqual(set(progress.statuses.values()), {"waiting"})

    def test_half_written_and_foreign_lines_are_ignored(self):
        self.write(
            [_event("task_started", "find_trending_companies")],
            tail='["not a record"]\n{"type": "task_completed", "task_na',
        )
        events = read_events(self.folder / "events.jsonl")
        self.assertEqual([e["type"] for e in events], ["task_started"])

    def test_statuses_counts_and_timing(self):
        self.write(
            [
                _event("task_started", "find_trending_companies", 1),
                _event(
                    "tool_usage_started",
                    "find_trending_companies",
                    3,
                    tool_name="aws_web_search",
                ),
                _event(
                    "llm_guardrail_completed",
                    "find_trending_companies",
                    5,
                    success=False,
                ),
                _event("task_completed", "find_trending_companies", 9),
                _event("task_started", "research_financials", 10),
                _event("task_started", "analyze_market", 10),
                _event("task_failed", "evaluate_risks", 12, error="raw provider text"),
                _event(
                    "llm_budget",
                    seconds=13,
                    action="reserved",
                    budget={"attempted": 4, "limit": 24},
                ),
            ]
        )
        progress = read_progress(self.folder)
        self.assertEqual(
            progress.statuses,
            {
                "find_trending_companies": "done",
                "research_financials": "working",
                "analyze_market": "working",
                "evaluate_risks": "failed",
                "rank_companies": "waiting",
                "generate_final_report": "waiting",
            },
        )
        # A search *tool* event alone is not a search: none were sent.
        self.assertEqual(progress.searches, {})
        self.assertEqual(progress.failed_checks, {"find_trending_companies": 1})
        self.assertEqual((progress.model_calls, progress.call_limit), (4, 24))
        self.assertEqual(progress.activity[0].seconds, 1.0)
        text = " ".join(line.text for line in progress.activity)
        self.assertNotIn("raw provider text", text)

    def test_real_searches_and_budgets_come_from_the_run_files(self):
        self.write([_event("task_started", "research_financials", 1)])
        (self.folder / "execution_config.json").write_text(
            json.dumps(
                {
                    "configuration": {
                        "execution": {
                            "discovery_max_searches": 2,
                            "financial_max_searches": 3,
                            "market_max_searches": 2,
                            "risk_max_searches": 2,
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        (self.folder / "activity.log").write_text(
            "2026-12-22T10:00:02+00:00 [financial] Outgoing AWS search #1; "
            "remaining stage budget 2\n"
            "2026-12-22T10:00:03+00:00 [financial] Search query: SECRET QUERY\n"
            "2026-12-22T10:00:04+00:00 [discovery] BLOCKED search: budget exhausted\n",
            encoding="utf-8",
        )
        progress = read_progress(self.folder)
        self.assertEqual(progress.searches, {"research_financials": 1})
        self.assertEqual(progress.total_search_limit, 9)
        lines = [a.text for a in progress.activity]
        self.assertEqual(
            lines,
            [
                "Gathering revenue, profit, debt and valuation figures.",
                "Ran web search 1 for finances.",
                (
                    "Search limit reached for find companies; "
                    "working with what it already collected."
                ),
            ],
        )

    def test_companies_come_from_approved_discovery(self):
        (self.folder / "01_discovery.json").write_text(
            json.dumps(
                {
                    "companies": [
                        {"D01": {"value": "<b>Chip</b> Co"}, "D02": {"value": "CHP"}}
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.write([_event("task_completed", "find_trending_companies")])
        line = read_progress(self.folder).activity[-1].text
        # Escaping happens when the text is drawn, not here.
        self.assertEqual(line, "Companies approved: <b>Chip</b> Co (CHP).")

    def test_skipped_tasks_come_from_the_summary(self):
        self.write(
            [_event("task_completed", "find_trending_companies")],
            summary={
                "started_at": START,
                "skipped_tasks": {"rank_companies": "no_approved_companies"},
            },
        )
        progress = read_progress(self.folder)
        self.assertEqual(progress.statuses["rank_companies"], "skipped")
        self.assertIn("no companies were approved", progress.activity[-1].text)

    def test_budget_denial_is_reported_once(self):
        denied = _event(
            "llm_budget", action="denied", budget={"attempted": 7, "limit": 7}
        )
        self.write([denied, denied, denied])
        lines = [a.text for a in read_progress(self.folder).activity]
        self.assertEqual(len(lines), 1)
        self.assertIn("limit of model calls", lines[0])

    def test_queries_and_model_output_never_reach_the_commentary(self):
        self.write(
            [
                _event(
                    "tool_usage_started",
                    "analyze_market",
                    tool_name="aws_web_search",
                    tool_args={"query": "SECRET QUERY"},
                ),
                _event(
                    "llm_call_completed",
                    "analyze_market",
                    response="SECRET MODEL OUTPUT",
                ),
            ]
        )
        text = " ".join(a.text for a in read_progress(self.folder).activity)
        self.assertNotIn("SECRET", text)


if __name__ == "__main__":
    unittest.main()
