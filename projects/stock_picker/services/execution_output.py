"""Small append-only console output using native CrewAI task events."""

import json
from contextlib import contextmanager
from time import perf_counter

from crewai.events.event_bus import crewai_event_bus
from crewai.events.types.task_events import (
    TaskCompletedEvent,
    TaskFailedEvent,
    TaskStartedEvent,
)
from pydantic import BaseModel

from shared.dates import research_timezone
from shared.execution_budget import LLMBudgetExceeded, get_execution_budget


@contextmanager
def execution_output(crew, settings, search_settings, inputs=None):
    """Print safe settings/progress and release this request's handlers on exit.

    No research content, credentials or provider exception messages are logged.
    Event handlers are filtered to this crew's six configured tasks.
    """
    names = {str(task.id): task.name for task in crew.tasks}
    registrations = []

    def task_status(status):
        def handler(source, event):
            task_id = str(getattr(event.task, "id", ""))
            if task_id in names:
                print(f"[stock-picker] task {names[task_id]}: {status}", flush=True)

        return handler

    for event_type, status in (
        (TaskStartedEvent, "started"),
        (TaskCompletedEvent, "completed"),
        (TaskFailedEvent, "failed"),
    ):
        handler = task_status(status)
        crewai_event_bus.on(event_type)(handler)
        registrations.append((event_type, handler))
    effective = settings.model_dump(mode="json")
    if inputs is not None:
        # Show effective request values, not defaults that CLI/UI overrode.
        effective.update(
            {key: inputs[key] for key in ("company_count", "news_days", "current_date")}
        )
    print(
        "[stock-picker] effective configuration: "
        + json.dumps(
            {
                **effective,
                "web_search": search_settings.model_dump(),
                "research_timezone": research_timezone().key,
            }
        ),
        flush=True,
    )
    started = perf_counter()
    outcome = "failed"
    try:
        yield
        outcome = (
            "completed_with_factual_fallback"
            if any(getattr(t, "_factual_fallback", False) for t in crew.tasks)
            else "succeeded"
        )
        from projects.stock_picker.runtime_context import get_validated_result

        try:
            discovery = get_validated_result("find_trending_companies")
        except RuntimeError:
            pass  # Standalone console observer does not own research approval.
        else:
            if not discovery.companies:
                outcome = "no_companies_found"
    except KeyboardInterrupt:
        outcome = "interrupted"
        raise
    except LLMBudgetExceeded:
        outcome = "budget_exhausted"
        raise
    finally:
        # Native task events can be queued. Drain console handlers before
        # unregistering; this is not a deadline or cancellation mechanism.
        try:
            crewai_event_bus.flush()
        finally:
            for event_type, handler in registrations:
                crewai_event_bus.off(event_type, handler)
        usage = crew.usage_metrics
        print(
            "[stock-picker] execution summary: "
            + json.dumps(
                {
                    "outcome": outcome,
                    "llm_call_budget": get_execution_budget().snapshot()
                    if get_execution_budget()
                    else None,
                    "duration_seconds": round(perf_counter() - started, 2),
                    "native_token_usage": usage.model_dump()
                    if isinstance(usage, BaseModel)
                    else None,
                    "usage_note": "Native CrewAI aggregate, not a billing total; shared LLM instances may double-count or accumulate usage.",
                }
            ),
            flush=True,
        )
