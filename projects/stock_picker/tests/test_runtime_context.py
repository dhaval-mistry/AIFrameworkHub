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


def create_inputs(industry: str) -> dict:
    """Create synthetic runtime inputs."""

    return {
        "industry": industry,
        "current_date": date(2026, 12, 7),
        "company_count": 2,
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
                initialize_research_context(create_inputs("Technology"))
                # Storage accepts BaseModel snapshots; reuse the context model
                # because payload shape is irrelevant to dependency invalidation.
                original = get_research_context().model_copy(deep=True)
                for name in order:
                    save_validated_result(name, original)
                save_validated_result("unrelated_snapshot", original)

                updated = original.model_copy(update={"industry": "Updated research"})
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
            initialize_research_context(create_inputs("Technology"))
            original = get_research_context()
            child = copy_context()
            child.run(save_validated_result, "hybrid_scoring", original)
            original.industry = "Mutated caller"
            self.assertEqual(
                get_validated_result("hybrid_scoring").industry, "Technology"
            )
            read = get_validated_result("hybrid_scoring")
            read.industry = "Mutated reader"
            self.assertEqual(
                child.run(get_validated_result, "hybrid_scoring").industry, "Technology"
            )
            child.run(save_validated_result, "research_financials", read)
            with self.assertRaises(RuntimeError):
                get_validated_result("hybrid_scoring")
            with research_execution_scope():
                initialize_research_context(create_inputs("Independent"))
                with self.assertRaises(RuntimeError):
                    get_validated_result("research_financials")
            self.assertEqual(
                get_validated_result("research_financials").industry, "Mutated reader"
            )

    def test_context_initialization(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("Technology"))

            self.assertEqual(
                get_research_context().industry,
                "Technology",
            )

    def test_context_cleanup(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("Technology"))

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_cleanup_after_exception(self):
        with self.assertRaises(ValueError), research_execution_scope():
            initialize_research_context(create_inputs("Banking"))

            raise ValueError("Simulated execution failure")

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_nested_context_isolation(self):
        with research_execution_scope():
            initialize_research_context(create_inputs("Technology"))

            with research_execution_scope():
                initialize_research_context(create_inputs("Banking"))

                self.assertEqual(
                    get_research_context().industry,
                    "Banking",
                )

            self.assertEqual(
                get_research_context().industry,
                "Technology",
            )

    def test_concurrent_context_isolation(self):
        barrier = Barrier(2)

        def execute(industry: str) -> str:
            with research_execution_scope():
                initialize_research_context(create_inputs(industry))

                # Ensure both requests are active simultaneously.
                barrier.wait(timeout=5)

                return get_research_context().industry

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(execute, "Technology")
            second = executor.submit(execute, "Banking")

            self.assertEqual(first.result(), "Technology")
            self.assertEqual(second.result(), "Banking")


if __name__ == "__main__":
    unittest.main()
