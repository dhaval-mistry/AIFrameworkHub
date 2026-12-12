"""Small native Task adapter for approval gates and safe async cleanup."""

from crewai import Task

from projects.stock_picker.runtime_context import (
    get_validated_result,
    register_research_future,
)


class ValidatedTask(Task):
    def execute_async(self, *args, **kwargs):
        # CrewAI 1.15.50 copies the current ContextVars into its native worker.
        # Check the service scope before spawning any background work.
        register_research_future()
        future = super().execute_async(*args, **kwargs)
        register_research_future(future)
        return future

    def execute_sync(self, *args, **kwargs):
        if self.name == "rank_companies":
            for name in (
                "find_trending_companies",
                "research_financials",
                "analyze_market",
                "evaluate_risks",
            ):
                get_validated_result(name)
        elif self.name == "generate_final_report":
            get_validated_result("rank_companies")
        return super().execute_sync(*args, **kwargs)
