
"""Offline tests for research context isolation and cleanup."""

import unittest

from datetime import date
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from projects.stock_picker.runtime_context import (
    initialize_research_context,
    get_research_context,
    research_execution_scope,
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

    def test_context_initialization(self):
        with research_execution_scope():
            initialize_research_context(
                create_inputs("Technology")
            )

            self.assertEqual(
                get_research_context().industry,
                "Technology",
            )

    def test_context_cleanup(self):
        with research_execution_scope():
            initialize_research_context(
                create_inputs("Technology")
            )

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_cleanup_after_exception(self):
        with self.assertRaises(ValueError):

            with research_execution_scope():
                initialize_research_context(
                    create_inputs("Banking")
                )

                raise ValueError("Simulated execution failure")

        with self.assertRaises(RuntimeError):
            get_research_context()

    def test_nested_context_isolation(self):
        with research_execution_scope():

            initialize_research_context(
                create_inputs("Technology")
            )

            with research_execution_scope():

                initialize_research_context(
                    create_inputs("Banking")
                )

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

                initialize_research_context(
                    create_inputs(industry)
                )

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
