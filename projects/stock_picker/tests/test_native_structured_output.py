"""Pin relevant CrewAI 1.15.50 formatting behavior without any model calls."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from crewai.agents.agent_executor import AgentExecutor
from crewai.tasks.task_output import TaskOutput
from test_validation import create_company, create_result

from projects.stock_picker.guardrails.company_discovery import (
    company_discovery_guardrail,
)
from projects.stock_picker.models.company import CompanyDiscoveryResult
from projects.stock_picker.runtime_context import (
    initialize_research_context,
    research_execution_scope,
)


class TestNativeStructuredOutput(unittest.TestCase):
    def test_tool_free_formatting_and_embedded_json_shortcut(self):
        report = create_result([create_company()])
        executor = SimpleNamespace(
            response_model=CompanyDiscoveryResult,
            original_tools=[object()],
            state=SimpleNamespace(
                messages=[{"role": "user", "content": "Synthetic existing research"}]
            ),
            request_within_rpm_limit=None,
            llm=object(),
            callbacks=[],
            task=None,
            agent=SimpleNamespace(verbose=False),
        )
        with patch(
            "crewai.agents.agent_executor.get_llm_response", return_value=report
        ) as call:
            # Native fitting detects embedded JSON but returns the original text.
            # Task-level guardrails must still reject that non-JSON raw answer.
            decorated = "Here is the research:\n" + report.model_dump_json()
            self.assertEqual(
                AgentExecutor._structured_final_answer(executor, decorated), decorated
            )
            call.assert_not_called()
            with research_execution_scope():
                initialize_research_context(
                    {
                        "industry": "Technology",
                        "current_date": "2026-12-07",
                        "company_count": 2,
                        "news_days": 90,
                        "risk_tolerance": "Moderate",
                        "investment_horizon": "Long",
                    }
                )
                output = TaskOutput(
                    description="Synthetic discovery", agent="manager", raw=decorated
                )
                self.assertFalse(company_discovery_guardrail(output)[0])
            # When fitting fails, native finalization requests the same history
            # with a schema and no tools: no search/delegation is dispatched.
            self.assertEqual(
                AgentExecutor._structured_final_answer(executor, "malformed {"), report
            )
            self.assertIs(
                call.call_args.kwargs["response_model"], CompanyDiscoveryResult
            )
            self.assertNotIn("tools", call.call_args.kwargs)
            self.assertEqual(call.call_args.kwargs["messages"], executor.state.messages)
            call.side_effect = RuntimeError("Synthetic provider failure")
            self.assertEqual(
                AgentExecutor._structured_final_answer(executor, "malformed {"),
                "malformed {",
            )
