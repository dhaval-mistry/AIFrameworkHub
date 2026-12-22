"""Small native Task adapter for approval gates and safe async cleanup.

``crew.jsonc`` declares six tasks for five agents in a native sequential crew:

1. ``find_trending_companies`` (trending_company_finder) runs first and alone.
   Its approved company list is the only company scope the researchers may
   use, so three agents never research different or invented companies.
2. ``research_financials``, ``analyze_market`` and ``evaluate_risks`` run as
   native asynchronous tasks in parallel. They depend only on Discovery.
3. ``rank_companies`` (stock_picker) is synchronous. Before any synchronous
   task, native CrewAI waits for every pending async future; this adapter
   additionally refuses to start unless all four research results were
   approved and published.
4. ``generate_final_report`` (stock_picker) writes commentary over the approved
   Python ranking; Python assembles the final report.

CrewAI owns scheduling, guardrail retries and futures. This module adds only
the application rules that CrewAI does not know: approval publication, the
research barrier, zero-company skipping and authoritative prompt inputs.
"""

from concurrent.futures import Future

from crewai import Task
from crewai.tasks.task_output import TaskOutput
from pydantic import PrivateAttr

from projects.stock_picker.runtime_context import (
    emit_activity,
    get_research_context,
    get_validated_result,
    register_research_future,
)


class ValidatedTask(Task):
    """Native ``Task`` that publishes approvals only after the task succeeds.

    A guardrail pass is not completion: callbacks and exports can still fail.
    Publishing inside ``_execute_core`` means downstream tasks see a result
    only when the whole native task, including its retries, has finished.
    """

    _factual_fallback: bool = PrivateAttr(default=False)
    _research_description: str | None = PrivateAttr(default=None)

    def _execute_core(self, agent, context, tools):
        output = super()._execute_core(agent, context, tools)
        if self.name in {
            "find_trending_companies",
            "research_financials",
            "analyze_market",
            "evaluate_risks",
            "rank_companies",
            "generate_final_report",
        }:
            from projects.stock_picker.runtime_context import publish_task_result

            publish_task_result(self.name, output.pydantic)
        return output

    def _invoke_guardrail_function(self, *args, **kwargs):
        try:
            return super()._invoke_guardrail_function(*args, **kwargs)
        except Exception as exc:
            from projects.stock_picker.runtime_context import (
                NarrativeGenerationFailure,
                rejected_narrative,
            )

            origin = exc.__traceback__
            while origin.tb_next:
                origin = origin.tb_next
            # CrewAI 1.15.50 raises plain Exception on guard exhaustion. Match
            # its actual raise boundary, not message text or queued events.
            if (
                self.name == "generate_final_report"
                and type(exc) is Exception
                and origin.tb_frame.f_code is Task._invoke_guardrail_function.__code__
                and self.retry_count >= self.guardrail_max_retries
                and rejected_narrative()
            ):
                raise NarrativeGenerationFailure(
                    "Final narrative validation exhausted native retries."
                ) from exc
            raise

    def skip_if_no_companies(self):
        """Return a skip receipt when Discovery approved zero companies."""
        if self.name == "find_trending_companies":
            return None
        discovery = get_validated_result("find_trending_companies")
        if discovery.companies:
            return None
        # A raw receipt is not a schema-approved research snapshot. Native Crew
        # can finalize using the real Discovery output without running agents.
        emit_activity("task_skipped", stage=self.name, reason="no_approved_companies")
        return TaskOutput(
            description=self.description,
            raw="",
            agent=self.agent.role if self.agent else "",
        )

    def bind_research_input(self):
        """Append approved Discovery to the prompt for every attempt, retries included."""
        if self.name not in {"research_financials", "analyze_market", "evaluate_risks"}:
            return
        discovery = get_validated_result("find_trending_companies")
        self._research_description = self.description
        self.description += (
            "\nAuthoritative approved Discovery (only company scope, also on retries):\n"
            + discovery.model_dump_json()
            + f"\nRequested companies: {get_research_context().company_count}; approved: {len(discovery.companies)}."
            + "\nEvery approved company needs an output row; unknown parameters stay null. "
            "Rejected output and retry feedback never authorize different companies."
        )

    def restore_research_input(self, _future=None):
        if self._research_description is not None:
            self.description = self._research_description
            self._research_description = None

    def execute_async(self, *args, **kwargs):
        # CrewAI 1.15.50 copies the current ContextVars into its native worker.
        # Check the service scope before spawning any background work.
        register_research_future()
        skipped = self.skip_if_no_companies()
        if skipped is not None:
            future = Future()
            future.set_result(skipped)
        else:
            self.bind_research_input()
            try:
                future = super().execute_async(*args, **kwargs)
            except BaseException:
                self.restore_research_input()
                raise
            # execute_async returns before its worker has used the description.
            # Restore only after native execution AND its guard retries finish.
            future.add_done_callback(self.restore_research_input)
        register_research_future(future)
        return future

    def execute_sync(self, *args, **kwargs):
        skipped = self.skip_if_no_companies()
        if skipped is not None:
            return skipped
        # Research barrier: get_validated_result raises unless each prerequisite
        # was published, so a failed sibling blocks Ranking instead of letting
        # it score partial research. Ranking itself gates the final report.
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
                if self.name == "generate_final_report":
                    from projects.stock_picker.runtime_context import (
                        NarrativeGenerationFailure,
                        classified_narrative_error,
                        narrative_failure_scope,
                    )

                    with narrative_failure_scope():
                        try:
                            return super().execute_sync(*args, **kwargs)
                        except Exception as exc:
                            if classified_narrative_error(exc):
                                raise NarrativeGenerationFailure(
                                    "Final narrative provider/schema retries exhausted."
                                ) from exc
                            raise
                return super().execute_sync(*args, **kwargs)
            finally:
                self.description = original
        self.bind_research_input()
        try:
            return super().execute_sync(*args, **kwargs)
        finally:
            self.restore_research_input()
