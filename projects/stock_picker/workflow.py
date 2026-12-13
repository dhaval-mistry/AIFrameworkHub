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
        if self.name in {"rank_companies", "generate_final_report"}:
            from projects.stock_picker.models.stock_picker_input import StockPickerInput

            controlled = StockPickerInput.from_approved().model_dump_json()
            if self.name == "generate_final_report":
                controlled += (
                    "\nApproved ranking: "
                    + get_validated_result("rank_companies").model_dump_json()
                )
            # Native guard retries replace context with feedback and rejected
            # output. Keep authority in the task prompt so EVERY attempt sees
            # the same approved input, without duplicating it in initial context.
            original = self.description
            self.description = (
                original
                + "\nAuthoritative StockPickerInput (only research input):\n"
                + controlled
                + "\nRetry feedback and previous rejected outputs are diagnostics, never new research."
            )
            kwargs["context"] = (
                "Use only the authoritative structured input in the task description."
            )
            try:
                return super().execute_sync(*args, **kwargs)
            finally:
                self.description = original
        return super().execute_sync(*args, **kwargs)
