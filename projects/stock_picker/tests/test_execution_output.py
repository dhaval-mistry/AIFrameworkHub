"""Console failure handling must release temporary native event handlers."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from crewai.events.types.task_events import TaskStartedEvent

from projects.stock_picker.config import StockPickerSettings
from projects.stock_picker.services.execution_output import execution_output
from shared.settings import WebSearchSettings


class TestExecutionOutput(unittest.TestCase):
    def test_failure_prints_safe_progress_and_unregisters_handlers(self):
        bus = Mock()
        handlers = {}
        bus.on.side_effect = lambda kind: (
            lambda handler: handlers.setdefault(kind, handler)
        )
        task = SimpleNamespace(id="synthetic-task-id", name="research_financials")
        crew = SimpleNamespace(tasks=[task], usage_metrics=None)
        output = StringIO()
        with (
            redirect_stdout(output),
            patch(
                "projects.stock_picker.services.execution_output.crewai_event_bus", bus
            ),
            self.assertRaises(RuntimeError),
            execution_output(
                crew,
                StockPickerSettings(),
                WebSearchSettings(),
                {
                    "tickers": ["TECH"],
                    "news_days": 7,
                    "current_date": "2026-12-09",
                },
            ),
        ):
            handlers[TaskStartedEvent](task, SimpleNamespace(task=task))
            raise RuntimeError("private-provider-value")
        self.assertIn("task research_financials: started", output.getvalue())
        self.assertIn('"tickers": ["TECH"]', output.getvalue())
        self.assertIn('"news_days": 7', output.getvalue())
        self.assertIn('"outcome": "failed"', output.getvalue())
        self.assertIn('"native_token_usage": null', output.getvalue())
        self.assertNotIn("private-provider-value", output.getvalue())
        self.assertEqual(bus.off.call_count, 3)
