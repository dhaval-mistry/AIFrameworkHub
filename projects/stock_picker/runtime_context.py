"""Execution-specific context for Stock Picker research."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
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


def initialize_research_context(inputs: dict) -> dict:
    """Validate and store the runtime research inputs."""

    context = ResearchContext.model_validate(inputs)

    _research_context.set(context)
    _validated_results.set(None)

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

    try:
        yield
    finally:
        _validated_results.reset(results_token)
        _research_context.reset(context_token)


# Store validated task results within the current execution.
_validated_results: ContextVar[dict[str, BaseModel] | None] = ContextVar(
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

    results = dict(_validated_results.get() or {})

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
    if task_name in order:
        for name in order[order.index(task_name) + 1 :]:
            results.pop(name, None)

    # Keep a separate snapshot to prevent accidental modification.
    results[task_name] = result.model_copy(deep=True)

    _validated_results.set(results)


def get_validated_result(
    task_name: str,
) -> BaseModel:
    """Retrieve an approved result from a previous task."""

    results = _validated_results.get() or {}

    if task_name not in results:
        raise RuntimeError(f"No validated result available for {task_name}.")

    return results[task_name].model_copy(deep=True)
