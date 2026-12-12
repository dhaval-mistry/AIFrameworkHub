"""Focused environment and effective native-object checks; no live providers."""

import os
import sys
import unittest
from types import ModuleType
from unittest.mock import patch

import test_execution as fixtures
from crewai.project.crew_loader import load_crew
from pydantic import ValidationError

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.runtime_context import (
    get_research_context,
)
from projects.stock_picker.services.execution import execute_stock_picker
from shared.environment import REPOSITORY_ROOT
from shared.settings import WebSearchSettings


class TestConfiguration(unittest.TestCase):
    def test_native_sequential_assignments_and_parallel_dependencies(self):
        module = ModuleType("llm_config")
        module.specialist_llm = fixtures.NeverCalledLLM(model="offline")
        with patch.dict(sys.modules, {"llm_config": module}):
            crew, _ = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
            configure_crew(crew, StockPickerSettings(verbose=False))
            self.assertIsNone(crew.manager_agent)
            self.assertEqual(crew.process.value, "sequential")
            self.assertTrue(all(not a.allow_delegation for a in crew.agents))
            for task in crew.tasks[1:4]:
                self.assertTrue(task.async_execution)
                self.assertEqual(
                    [t.name for t in task.context], ["find_trending_companies"]
                )
            self.assertEqual(
                [a.tools[0].research_stage for a in crew.agents[:4]],
                ["discovery", "financial", "market", "risk"],
            )
            self.assertEqual(crew.agents[-1].tools[0].name, "Stock Scoring Tool")

    def test_defaults_and_invalid_settings_fail_before_loading_or_authentication(self):
        with patch.dict(os.environ, {}, clear=True):
            defaults = StockPickerSettings.from_environment()
            self.assertEqual(
                (defaults.company_count, defaults.news_days),
                (1, 30),
            )
            self.assertEqual(WebSearchSettings.from_environment().default_results, 5)
            self.assertEqual(
                (
                    defaults.risk_max_iter,
                    defaults.analyst_max_iter,
                    defaults.risk_guardrail_max_retries,
                    defaults.ranking_guardrail_max_retries,
                ),
                (3, 3, 1, 1),
            )
        for values in (
            {"STOCK_PICKER_MARKET_MAX_ITER": "0"},
            {"STOCK_PICKER_MARKET_MAX_ITER": "101"},
            {"STOCK_PICKER_GUARDRAIL_MAX_RETRIES": "-1"},
            {"STOCK_PICKER_COMPANY_COUNT": "11"},
            {"STOCK_PICKER_NEWS_DAYS": "0"},
            {"STOCK_PICKER_VERBOSE": "yes"},
            {"WEB_SEARCH_DEFAULT_RESULTS": "5", "WEB_SEARCH_MAX_RESULTS": "4"},
            {"WEB_SEARCH_MAX_RESULTS": "26"},
        ):
            with (
                self.subTest(values=values),
                patch.dict(os.environ, values),
                patch("projects.stock_picker.services.execution.load_environment"),
                patch("crewai.project.crew_loader.load_crew") as loader,
                patch(
                    "projects.stock_picker.services.execution.check_aws_authentication"
                ) as auth,
                self.assertRaises(ValidationError),
            ):
                execute_stock_picker({"industry": "Technology"})
            loader.assert_not_called()
            auth.assert_not_called()
            with self.assertRaises(RuntimeError):
                get_research_context()

    def test_effective_manager_specialists_tasks_and_search_schema(self):
        module = ModuleType("llm_config")
        module.specialist_llm = fixtures.NeverCalledLLM(model="offline")
        module.manager_llm = fixtures.NeverCalledLLM(model="offline")
        with (
            patch.dict(sys.modules, {"llm_config": module}),
            patch.dict(
                os.environ,
                {
                    "WEB_SEARCH_DEFAULT_RESULTS": "5",
                    "WEB_SEARCH_MAX_RESULTS": "6",
                },
            ),
        ):
            crew, defaults = load_crew(
                REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"
            )
            settings = StockPickerSettings(
                discovery_max_iter=3,
                financial_max_iter=4,
                market_max_iter=5,
                risk_max_iter=6,
                analyst_max_iter=7,
                guardrail_max_retries=4,
                risk_guardrail_max_retries=1,
                ranking_guardrail_max_retries=0,
                verbose=False,
            )
            configure_crew(crew, settings)
            self.assertEqual(crew.process.value, "sequential")
            self.assertEqual(len(crew.agents), 5)
            self.assertEqual(len(crew.tasks), 6)
            self.assertIsNone(crew.manager_agent)
            self.assertFalse(crew.verbose)
            self.assertEqual([a.max_iter for a in crew.agents], [3, 4, 5, 6, 7])
            self.assertTrue(
                all(not a.verbose and not a.allow_delegation for a in crew.agents)
            )
            self.assertEqual(
                [t.guardrail_max_retries for t in crew.tasks], [4, 4, 4, 1, 0, 4]
            )
            self.assertTrue(all(callable(t.guardrail) for t in crew.tasks))
            self.assertTrue(all(t.output_pydantic is not None for t in crew.tasks))
            self.assertFalse(crew.memory)
            self.assertFalse(crew.planning)
            self.assertNotIn("company_count", defaults)
            self.assertNotIn("news_days", defaults)
            for agent in crew.agents[:4]:
                tool = agent.tools[0]
                schema = tool.args_schema.model_json_schema()["properties"][
                    "max_results"
                ]
                self.assertEqual((schema["default"], schema["maximum"]), (5, 6))
                with self.assertRaises(ValidationError):
                    tool.args_schema(query="synthetic", max_results=7)

    def test_research_overrides_configured_defaults_but_not_safety_limits(self):
        # Reuse the existing service boundary fixture rather than execute agents.
        helper = fixtures.TestExecution()
        helper.setUp()
        try:
            with patch.dict(
                os.environ,
                {"STOCK_PICKER_COMPANY_COUNT": "2", "STOCK_PICKER_NEWS_DAYS": "14"},
            ):
                execute_stock_picker({"industry": "Technology"})
                self.assertEqual(
                    helper.crew.kickoff.call_args.kwargs["inputs"]["company_count"], 2
                )
                self.assertEqual(
                    helper.crew.kickoff.call_args.kwargs["inputs"]["news_days"], 14
                )
                execute_stock_picker(
                    {"industry": "Technology", "company_count": 3, "news_days": 7}
                )
                self.assertEqual(
                    helper.crew.kickoff.call_args.kwargs["inputs"]["company_count"], 3
                )
                self.assertEqual(
                    helper.crew.kickoff.call_args.kwargs["inputs"]["news_days"], 7
                )
                count = helper.crew.kickoff.call_count
                with self.assertRaises(ValidationError):
                    execute_stock_picker(
                        {"industry": "Technology", "manager_max_iter": 99}
                    )
                self.assertEqual(helper.crew.kickoff.call_count, count)
        finally:
            helper.doCleanups()
