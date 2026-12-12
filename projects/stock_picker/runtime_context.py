"""Execution-specific context for Stock Picker research."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from threading import Lock, RLock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ResearchContext(BaseModel):
    """Validated runtime inputs for an individual research request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    industry: str = Field(min_length=1)

    current_date: date

    company_count: int = Field(ge=1, le=10, strict=True)

    news_days: int = Field(gt=0, strict=True)

    risk_tolerance: Literal["Low", "Moderate", "High"]

    investment_horizon: Literal["Short", "Medium", "Long"]


# ContextVar isolates values across compatible execution contexts
# instead of sharing one mutable global value across requests.
_research_context: ContextVar[ResearchContext | None] = ContextVar(
    "stock_picker_research_context", default=None
)

# Optional execution-local I/O observer; business validation remains independent
# of storage. Native tool workers inherit this binding through copied contexts.
_result_writer: ContextVar[Callable | None] = ContextVar(
    "validated_result_writer", default=None
)


@contextmanager
def validated_result_persistence(writer: Callable) -> Iterator[None]:
    """Observe successful saves synchronously in their actual execution context."""
    token = _result_writer.set(writer)
    try:
        yield
    finally:
        _result_writer.reset(token)


def initialize_research_context(inputs: dict) -> dict:
    """Validate and store the runtime research inputs."""

    context = ResearchContext.model_validate(inputs)

    _research_context.set(context)
    # Copied native tool contexts share this execution-local holder, not a global budget.
    _search_usage.set(
        ({name: 0 for name in ("discovery", "financial", "market", "risk")}, Lock())
    )
    _validated_results.set(({}, set(), RLock()))

    # Preserve the original inputs for CrewAI task interpolation.
    return inputs


def get_research_context() -> ResearchContext:
    """Retrieve the context for the current research execution."""

    context = _research_context.get()

    if context is None:
        raise RuntimeError("Research context has not been initialized.")

    return context


@contextmanager
def research_execution_scope() -> Iterator[None]:
    """Isolate runtime inputs and validated research results."""

    context_token = _research_context.set(None)
    results_token = _validated_results.set(None)
    writer_token = _result_writer.set(None)
    search_token = _search_usage.set(None)

    try:
        yield
    finally:
        _validated_results.reset(results_token)
        _research_context.reset(context_token)
        _result_writer.reset(writer_token)
        _search_usage.reset(search_token)


# Store validated task results within the current execution.
_validated_results: ContextVar[tuple | None] = ContextVar(
    "stock_picker_validated_results",
    default=None,
)


def save_validated_result(
    task_name: str,
    result: BaseModel,
) -> None:
    """Store a validated result for downstream guardrails."""

    # Ensure a research execution has been initialized.
    get_research_context()

    # Mutate the execution-local holder: ContextVar.set in a copied worker
    # would replace only that worker binding, hiding scoring from the manager.
    results, _, lock = _validated_results.get()

    with lock:
        # Each later stage depends on earlier research, directly or transitively.
        # A successful replacement invalidates the entire suffix, not only scores
        # and reports. Conservative invalidation also applies to equivalent saves.
        order = (
            "find_trending_companies",
            "research_financials",
            "analyze_market",
            "evaluate_risks",
            "hybrid_scoring",
            "rank_companies",
            "generate_final_report",
        )
        invalidated = order[order.index(task_name) + 1 :] if task_name in order else ()
        if task_name in order:
            for name in invalidated:
                results.pop(name, None)

        # Keep a separate snapshot to prevent accidental modification.
        results[task_name] = result.model_copy(deep=True)

        if writer := _result_writer.get():
            writer(task_name, result.model_copy(deep=True), invalidated)


def save_scoring_result(result: BaseModel) -> bool:
    """Save scoring only before ranking approval, atomically with that check.

    Reporting must read the accepted ranking, not replace its scoring authority.
    The existing RLock permits the general save to retain its normal deep-copy,
    invalidation and artifact-observer behavior inside this protected operation.
    """
    get_research_context()
    results, _, lock = _validated_results.get()
    with lock:
        if "rank_companies" in results:
            return False
        save_validated_result("hybrid_scoring", result)
        return True


def get_validated_result(
    task_name: str,
) -> BaseModel:
    """Retrieve an approved result from a previous task."""

    state = _validated_results.get()
    if state is None:
        raise RuntimeError(f"No validated result available for {task_name}.")
    results, _, lock = state
    with lock:
        if task_name not in results:
            raise RuntimeError(f"No validated result available for {task_name}.")
        return results[task_name].model_copy(deep=True)


def record_collected_evidence(results: list[dict]) -> None:
    """Record URLs only at the actual search-result boundary, never from LLM claims."""
    from pydantic import HttpUrl, TypeAdapter

    get_research_context()
    _, urls, lock = _validated_results.get()
    with lock:
        for item in results:
            if item.get("url") and item.get("text", "").strip():
                try:
                    urls.add(str(TypeAdapter(HttpUrl).validate_python(item["url"])))
                except ValueError:
                    # An unusable URL is not verified evidence and must not
                    # turn a completed paid search into a retry.
                    continue


def get_collected_urls() -> set[str]:
    """Return a defensive copy of evidence collected within this execution."""
    get_research_context()
    _, urls, lock = _validated_results.get()
    with lock:
        return set(urls)


_search_usage: ContextVar[tuple | None] = ContextVar(
    "stock_picker_search_usage", default=None
)


def reserve_search(stage: str, limit: int) -> None:
    """Reserve immediately before AWS; failures count and retries never reset it."""
    state = _search_usage.get()
    if state is None:
        raise RuntimeError("Research search context has not been initialized.")
    counts, lock = state
    with lock:
        if counts[stage] >= limit:
            raise RuntimeError(
                "Search budget exhausted. Use existing evidence and disclose missing information; do not search again."
            )
        counts[stage] += 1
