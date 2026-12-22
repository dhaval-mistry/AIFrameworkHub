"""Real native Bedrock handlers; AWS transport alone is replaced."""

import asyncio
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from crewai.llms.providers.bedrock.completion import BedrockCompletion
from crewai.utilities.converter import Converter, ConverterError
from phase3_native_fixtures import native_search_run
from pydantic import BaseModel, ValidationError
from qualitative_native_fixtures import aws_response

from projects.stock_picker.config import StockPickerSettings, configure_crew
from shared.execution_budget import (
    LLMBudgetExceeded,
    execution_budget_scope,
    get_execution_budget,
)
from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM


class Answer(BaseModel):
    value: int


def text_response(text="fixture"):
    response = aws_response({})
    response["output"]["message"]["content"] = [{"text": text}]
    response["stopReason"] = "end_turn"
    return response


def chunks():
    return [
        {"messageStart": {"role": "assistant"}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "fixture"}}},
        {"messageStop": {"stopReason": "end_turn"}},
        {
            "metadata": {
                "usage": {"inputTokens": 2, "outputTokens": 1, "totalTokens": 3}
            }
        },
    ]


class TestExecutionBudget(unittest.TestCase):
    def test_atomic_concurrent_native_calls_and_scope_cleanup(self):
        # Every contender starts together. The denial cannot race a check-then-
        # increment, and admitted requests may finish safely after denial.
        gate, lock = Barrier(20), Lock()
        actual = []

        def converse(**request):
            with lock:
                actual.append(request)
            return text_response()

        client = SimpleNamespace(converse=Mock(side_effect=converse))
        with patch.object(BedrockCompletion, "_build_sync_client", return_value=client):
            llm = CompatibleBedrockLLM(model="deepseek.v3.2")
            with execution_budget_scope(5) as budget:

                def worker():
                    gate.wait(timeout=10)
                    try:
                        llm.call("offline")
                        return "completed"
                    except LLMBudgetExceeded:
                        return "denied"

                with ThreadPoolExecutor(max_workers=20) as pool:
                    futures = [
                        pool.submit(copy_context().run, worker) for _ in range(20)
                    ]
                    outcomes = [f.result(timeout=20) for f in futures]
                self.assertEqual(outcomes.count("completed"), 5)
                self.assertEqual(outcomes.count("denied"), 15)
                snapshot = budget.snapshot()
                self.assertEqual(len(actual), 5)
                self.assertEqual(snapshot["reserved"], 5)
                self.assertEqual(snapshot["attempted"], 5)
                self.assertEqual(snapshot["completed"], 5)
                self.assertEqual(snapshot["failed"], 0)
                self.assertEqual(snapshot["in_flight"], 0)
            self.assertIsNone(get_execution_budget())
            with execution_budget_scope(1) as second:
                llm.call("independent run")
                self.assertEqual(second.snapshot()["completed"], 1)
                self.assertFalse(second.snapshot()["stopped"])

    def test_native_schema_failure_and_converter_retry_share_allowance(self):
        for asynchronous in (False, True):
            response = aws_response({"value": "bad"})
            client = SimpleNamespace(converse=Mock(return_value=response))
            async_client = SimpleNamespace(converse=AsyncMock(return_value=response))
            with (
                self.subTest(asynchronous=asynchronous),
                patch.object(
                    BedrockCompletion, "_build_sync_client", return_value=client
                ),
                patch.object(
                    BedrockCompletion,
                    "_ensure_async_client",
                    new=AsyncMock(return_value=async_client),
                ),
                execution_budget_scope(2) as budget,
            ):
                llm = CompatibleBedrockLLM(model="deepseek.v3.2")
                converter = Converter(
                    llm=llm,
                    text="offline fixture",
                    model=Answer,
                    instructions="Return Answer",
                    max_attempts=4,
                )
                with self.assertRaises(ConverterError):
                    if asynchronous:
                        asyncio.run(converter.ato_pydantic())
                    else:
                        converter.to_pydantic()
                transport = async_client if asynchronous else client
                self.assertEqual(transport.converse.call_count, 2)
                self.assertEqual(budget.snapshot()["failed"], 2)
                self.assertEqual(budget.snapshot()["denied"], 2)

    def test_internal_native_tool_followup_requires_second_reservation(self):
        response = aws_response({})
        tool = response["output"]["message"]["content"][0]["toolUse"]
        tool.update(name="lookup", input={})
        client = SimpleNamespace(converse=Mock(side_effect=[response, text_response()]))
        with patch.object(BedrockCompletion, "_build_sync_client", return_value=client):
            llm = CompatibleBedrockLLM(model="deepseek.v3.2")
            with execution_budget_scope(1) as budget:
                with self.assertRaises(LLMBudgetExceeded):
                    llm.call(
                        "offline",
                        available_functions={"lookup": lambda: "fixture"},
                        tools=[
                            {
                                "type": "function",
                                "function": {
                                    "name": "lookup",
                                    "parameters": {"type": "object", "properties": {}},
                                },
                            }
                        ],
                    )
                self.assertEqual(client.converse.call_count, 1)
                self.assertEqual(budget.snapshot()["failed"], 1)
                self.assertEqual(budget.snapshot()["denied"], 1)

    def test_stream_async_and_async_stream_native_handlers(self):
        async def stream():
            for chunk in chunks():
                yield chunk

        sync_client = SimpleNamespace(
            converse_stream=Mock(side_effect=lambda **kw: {"stream": iter(chunks())})
        )
        async_client = SimpleNamespace(
            converse=AsyncMock(return_value=text_response()),
            converse_stream=AsyncMock(side_effect=lambda **kw: {"stream": stream()}),
        )
        with (
            patch.object(
                BedrockCompletion, "_build_sync_client", return_value=sync_client
            ),
            patch.object(
                BedrockCompletion,
                "_ensure_async_client",
                new=AsyncMock(return_value=async_client),
            ),
            execution_budget_scope(3) as budget,
        ):
            llm = CompatibleBedrockLLM(model="deepseek.v3.2", stream=True)
            self.assertEqual(llm.call("offline"), "fixture")
            llm.stream = False
            self.assertEqual(asyncio.run(llm.acall("offline")), "fixture")
            llm.stream = True
            self.assertEqual(asyncio.run(llm.acall("offline")), "fixture")
            with self.assertRaises(LLMBudgetExceeded):
                asyncio.run(llm.acall("not sent"))
            self.assertEqual(budget.snapshot()["completed"], 3)
            self.assertEqual(
                {r["route"] for r in budget.snapshot()["calls"]},
                {"stream", "async", "async_stream"},
            )
            self.assertEqual(async_client.converse.call_count, 1)
            self.assertEqual(async_client.converse_stream.call_count, 1)
            self.assertEqual(sync_client.converse_stream.call_count, 1)

    def test_observer_failure_preserves_native_results_and_attempt_counts(self):
        client = SimpleNamespace(
            converse=Mock(
                side_effect=[text_response(), ValueError("offline provider failure")]
            )
        )
        observer = Mock(side_effect=OSError("offline storage failure"))
        with (
            patch.object(BedrockCompletion, "_build_sync_client", return_value=client),
            execution_budget_scope(2, observer) as budget,
        ):
            llm = CompatibleBedrockLLM(model="deepseek.v3.2")
            self.assertEqual(llm.call("offline"), "fixture")
            with self.assertRaisesRegex(RuntimeError, "offline provider failure"):
                llm.call("offline")
            with self.assertRaises(LLMBudgetExceeded):
                llm.call("denied")
        self.assertEqual(client.converse.call_count, 2)
        snapshot = budget.snapshot()
        self.assertEqual(
            (snapshot["completed"], snapshot["failed"], snapshot["denied"]), (1, 1, 1)
        )
        self.assertEqual(snapshot["diagnostic_failures"], 5)
        self.assertEqual(len(snapshot["calls"]), 2)
        for notice in observer.call_args_list:
            self.assertNotIn("calls", notice.kwargs["budget"])

    def test_invalid_configuration_and_unsupported_provider_fail_closed(self):
        for value in (0, -1, True, 1.5, "1.5", ""):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                StockPickerSettings(max_llm_calls=value)
        crew = SimpleNamespace(
            agents=[SimpleNamespace(llm=object(), function_calling_llm=None)],
            function_calling_llm=None,
        )
        with self.assertRaisesRegex(ValueError, "every active model"):
            configure_crew(crew, StockPickerSettings())

    def test_stock_picker_without_service_scope_blocks_taskless_conversion(self):
        from shared.frameworks.crewai.llm_factory import create_llm

        client = SimpleNamespace(converse=Mock(return_value=text_response()))
        async_client = SimpleNamespace(converse=AsyncMock())
        with (
            patch.dict(os.environ, {"STOCK_PICKER_MODEL": "bedrock/deepseek.v3.2"}),
            patch.object(BedrockCompletion, "_build_sync_client", return_value=client),
            patch.object(
                BedrockCompletion,
                "_ensure_async_client",
                new=AsyncMock(return_value=async_client),
            ),
        ):
            llm = create_llm("STOCK_PICKER_MODEL", requires_execution_budget=True)
            converter = Converter(
                llm=llm,
                text="offline",
                model=Answer,
                instructions="Return Answer",
                max_attempts=2,
            )
            with self.assertRaisesRegex(ConverterError, "budgeted application"):
                converter.to_pydantic()
            with self.assertRaisesRegex(ConverterError, "budgeted application"):
                asyncio.run(converter.ato_pydantic())
            client.converse.assert_not_called()
            async_client.converse.assert_not_called()
            generic = create_llm("STOCK_PICKER_MODEL")
            self.assertEqual(generic.call("offline"), "fixture")
            client.converse.assert_called_once()

    def test_native_full_run_exact_limit_and_exhaustion_artifacts(self):
        root = os.getenv("STOCK_PICKER_BUDGET_TEST_OUTPUT_DIR")
        with tempfile.TemporaryDirectory() as temporary:
            for limit, scenario in (
                (10, "normal"),
                (2, "normal"),
                (7, "normal"),
                (9, "normal"),
                (10, "narrative_failure"),
            ):
                with (
                    self.subTest(limit=limit, scenario=scenario),
                    patch.dict(os.environ, {"STOCK_PICKER_MAX_LLM_CALLS": str(limit)}),
                ):
                    directory = Path(root or temporary) / f"limit_{limit}_{scenario}"
                    result, run, calls, searches, error = native_search_run(
                        directory, scenario=scenario
                    )
                    summary = json.loads((run / "execution_summary.json").read_text())
                    counts = summary["llm_call_budget"]
                    self.assertEqual(counts["reserved"], limit)
                    self.assertEqual(counts["attempted"], len(calls))
                    self.assertLessEqual(len(calls), limit)
                    self.assertEqual(counts["in_flight"], 0)
                    self.assertIsNone(get_execution_budget())
                    activity = (run / "activity.log").read_text(encoding="utf-8")
                    self.assertIn("LLM allowance", activity)
                    if limit == 10 and scenario == "normal":
                        self.assertIsNone(error, error)
                        self.assertIsNotNone(result)
                        self.assertEqual(summary["outcome"], "succeeded")
                        self.assertEqual(counts["completed"], 10)
                        self.assertEqual(len(searches), 9)
                        self.assertTrue((run / "06_final_report.md").exists())
                    else:
                        self.assertIn("LLMBudgetExceeded", error)
                        self.assertIsNone(result)
                        self.assertEqual(summary["outcome"], "budget_exhausted")
                        self.assertFalse(summary["factual_fallback_generated"])
                        self.assertFalse((run / "06_final_report.json").exists())
                        self.assertIn("DENIED", activity)
