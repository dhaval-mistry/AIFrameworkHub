"""Focused environment and effective native-object checks; no live providers."""

import os
import sys
import unittest
from contextvars import copy_context
from types import ModuleType
from unittest.mock import patch

import test_execution as fixtures
from crewai import Agent
from crewai.project.crew_loader import load_crew
from pydantic import ValidationError
from test_validation import create_company, create_result

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    research_execution_scope,
    save_validated_result,
)
from projects.stock_picker.services.execution import execute_stock_picker
from shared.environment import REPOSITORY_ROOT
from shared.settings import WebSearchSettings


class TestConfiguration(unittest.TestCase):
    def test_native_hierarchy_manager_only_delegates_while_worker_keeps_search(self):
        module = ModuleType("llm_config")
        module.specialist_llm = fixtures.NeverCalledLLM(model="offline")
        module.manager_llm = fixtures.NeverCalledLLM(model="offline")
        with (
            patch.dict(sys.modules, {"llm_config": module}),
            research_execution_scope(),
        ):
            crew, _ = load_crew(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")
            configure_crew(crew, StockPickerSettings(verbose=False))
            self.assertTrue(all(not task.tools for task in crew.tasks))
            self.assertEqual(
                [agent.tools[0].research_stage for agent in crew.agents[:4]],
                ["discovery", "financial", "market", "risk"],
            )
            self.assertEqual(len(crew.agents[-1].tools), 1)
            self.assertEqual(crew.agents[-1].tools[0].name, "Stock Scoring Tool")
            # One real native hierarchical task isolates the demonstrated
            # permission boundary. No model or provider response is requested.
            crew.tasks = crew.tasks[:1]
            crew.tracing = False
            seen = []

            def respond(agent, task, context=None, tools=None):
                if agent is crew.manager_agent:
                    self.assertEqual(
                        {tool.name for tool in tools},
                        {"Delegate work to coworker", "Ask question to coworker"},
                    )
                    delegate = next(
                        tool
                        for tool in tools
                        if tool.name == "Delegate work to coworker"
                    )
                    return copy_context().run(
                        delegate.run,
                        task="Synthetic discovery",
                        context="Existing synthetic context",
                        coworker=crew.agents[0].role,
                    )
                save_validated_result(
                    "delegated_probe", create_result([create_company()])
                )
                seen.append(agent.role)
                self.assertEqual([tool.name for tool in task.tools], ["AWS Web Search"])
                return create_result([create_company()]).model_dump_json()

            with patch.object(
                Agent, "execute_task", autospec=True, side_effect=respond
            ):
                crew.kickoff(
                    inputs={
                        "industry": "Technology",
                        "current_date": "2026-12-07",
                        "company_count": 1,
                        "news_days": 30,
                        "risk_tolerance": "Moderate",
                        "investment_horizon": "Long",
                    }
                )
            self.assertEqual(
                get_validated_result("delegated_probe").companies[0].ticker, "AAA"
            )
            self.assertEqual(seen, ["trending_company_finder"])
            self.assertEqual(
                get_validated_result("find_trending_companies").companies[0].ticker,
                "AAA",
            )

    def test_defaults_and_invalid_settings_fail_before_loading_or_authentication(self):
        with patch.dict(os.environ, {}, clear=True):
            defaults = StockPickerSettings.from_environment()
            self.assertEqual(
                (defaults.manager_max_iter, defaults.company_count, defaults.news_days),
                (8, 1, 30),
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
            {"STOCK_PICKER_MANAGER_MAX_ITER": "0"},
            {"STOCK_PICKER_MANAGER_MAX_ITER": "101"},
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
                manager_max_iter=11,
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
            self.assertEqual(crew.process.value, "hierarchical")
            self.assertEqual(len(crew.agents), 5)
            self.assertEqual(len(crew.tasks), 6)
            self.assertEqual(crew.manager_agent.max_iter, 11)
            self.assertTrue(crew.manager_agent.allow_delegation)
            self.assertFalse(crew.manager_agent.verbose)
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
