"""Offline tests for research context isolation and cleanup."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import date
from threading import Barrier

from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    initialize_research_context,
    research_execution_scope,
    save_validated_result,
)


def create_inputs(ticker: str) -> dict:
    """Create synthetic runtime inputs; the ticker marks each context."""

    return {
        "tickers": [ticker],
        "current_date": date(2026, 12, 7),
        "news_days": 90,
        "risk_tolerance": "Moderate",
        "investment_horizon": "Long",
    }


class TestRuntimeContext(unittest.TestCase):
    def test_replacing_each_stage_invalidates_its_complete_downstream_suffix(self):
        order = (
            "find_trending_companies",
            "research_financials",
            "analyze_market",
            "evaluate_risks",
            "hybrid_scoring",
            "rank_companies",
            "generate_final_report",
        )
        for index, stage in enumerate(order):
            with self.subTest(stage=stage), research_execution_scope():
                initialize_research_context(create_inputs("TECH"))
                # Storage accepts BaseModel snapshots; reuse the context model
                # because payload shape is irrelevant to dependency invalidation.
                original = get_research_context().model_copy(deep=True)
                for name in order:
                    save_validated_result(name, original)
                save_validated_result("unrelated_snapshot", original)

                updated = original.model_copy(update={"tickers": ["UPDT"]})
                save_validated_result(stage, updated)

                self.assertEqual(get_validated_result(stage), updated)
                for name in order[:index]:
                    self.assertEqual(get_validated_result(name), original)
                for name in order[index + 1 :]:
                    if stage in order[1:4] and name in order[1:4]:
                        self.assertEqual(get_validated_result(name), original)
                        continue
                    with self.assertRaisesRegex(RuntimeError, name):
                        get_validated_result(name)
                self.assertEqual(get_validated_result("unrelated_snapshot"), original)

    def test_copied_context_shares_snapshots_not_mutable_model_references(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("TECH"))
            original = get_research_context()
            child = copy_context()
            child.run(save_validated_result, "hybrid_scoring", original)
            original.tickers = ["MUTC"]
            self.assertEqual(get_validated_result("hybrid_scoring").tickers, ["TECH"])
            read = get_validated_result("hybrid_scoring")
            read.tickers = ["MUTR"]
            self.assertEqual(
                child.run(get_validated_result, "hybrid_scoring").tickers, ["TECH"]
            )
            child.run(save_validated_result, "research_financials", read)
            with self.assertRaises(RuntimeError):
                get_validated_result("hybrid_scoring")
            with research_execution_scope():
                initialize_research_context(create_inputs("INDEP"))
                with self.assertRaises(RuntimeError):
                    get_validated_result("research_financials")
            self.assertEqual(
                get_validated_result("research_financials").tickers, ["MUTR"]
            )

    def test_context_initialization(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("TECH"))

            self.assertEqual(
                get_research_context().tickers,
                ["TECH"],
            )

    def test_context_cleanup(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("TECH"))

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_cleanup_after_exception(self):
        with self.assertRaises(ValueError), research_execution_scope():
            initialize_research_context(create_inputs("BANK"))

            raise ValueError("Simulated execution failure")

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_nested_context_isolation(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("TECH"))

            with research_execution_scope():
                initialize_research_context(create_inputs("BANK"))

                self.assertEqual(
                    get_research_context().tickers,
                    ["BANK"],
                )

            self.assertEqual(
                get_research_context().tickers,
                ["TECH"],
            )

    def test_concurrent_context_isolation(self):
        barrier = Barrier(2)

        def execute(ticker: str) -> list[str]:
            with research_execution_scope():
                initialize_research_context(create_inputs(ticker))

                # Ensure both requests are active simultaneously.
                barrier.wait(timeout=5)

                return get_research_context().tickers

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(execute, "TECH")
            second = executor.submit(execute, "BANK")

            self.assertEqual(first.result(), ["TECH"])
            self.assertEqual(second.result(), ["BANK"])


if __name__ == "__main__":
    unittest.main()
