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
        ({name: 0 for name in ("discovery", "financial", "market", "risk")}, Lock(), {})
    )
    _validated_results.set(({}, {}, RLock()))
    _validation_records.set((set(), RLock()))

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
    futures_token = _research_futures.set([])
    activity_token = _activity_writer.set(None)
    validation_token = _validation_records.set(None)

    try:
        yield
    finally:
        with drain_research_tasks():
            pass
        _activity_writer.reset(activity_token)
        _validation_records.reset(validation_token)
        _research_futures.reset(futures_token)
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
    # would replace only that worker binding, hiding scoring from downstream tasks.
    results, _, lock = _validated_results.get()

    with lock:
        # Invalidate actual dependents, not independent research siblings.
        # Conservative invalidation also applies to equivalent saves so no
        # downstream approval can accidentally retain stale inputs.
        dependencies = {
            "find_trending_companies": (
                "research_financials",
                "analyze_market",
                "evaluate_risks",
                "hybrid_scoring",
                "rank_companies",
                "generate_final_report",
            ),
            "research_financials": (
                "hybrid_scoring",
                "rank_companies",
                "generate_final_report",
            ),
            "analyze_market": (
                "hybrid_scoring",
                "rank_companies",
                "generate_final_report",
            ),
            "evaluate_risks": (
                "hybrid_scoring",
                "rank_companies",
                "generate_final_report",
            ),
            "hybrid_scoring": ("rank_companies", "generate_final_report"),
            "rank_companies": ("generate_final_report",),
        }
        invalidated = dependencies.get(task_name, ())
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


def record_collected_evidence(
    results: list[dict], stage: str = "discovery"
) -> list[dict]:
    """Register complete collected results under unique execution-owned IDs.

    Duplicate URLs reuse an ID within a stage, but not across independent stages.
    IDs are allocated under the same lock as snapshots and cannot collide.
    """
    from copy import deepcopy

    from pydantic import HttpUrl, TypeAdapter

    get_research_context()
    _, evidence, lock = _validated_results.get()
    registered = []
    with lock:
        for item in results:
            if not item.get("url") or not item.get("text", "").strip():
                continue
            try:
                url = str(TypeAdapter(HttpUrl).validate_python(item["url"]))
            except ValueError:
                continue
            existing = next(
                (
                    key
                    for key, record in evidence.items()
                    if record["stage"] == stage and record["url"] == url
                ),
                None,
            )
            evidence_id = existing or f"E{len(evidence) + 1:03d}"
            if existing is None:
                evidence[evidence_id] = {
                    **deepcopy(item),
                    "url": url,
                    "stage": stage,
                    "evidence_id": evidence_id,
                }
            registered.append(deepcopy(evidence[evidence_id]))
            emit_activity("collected", **evidence[evidence_id])
    return registered


def resolve_evidence(evidence_id: str) -> dict:
    """Resolve only actual collected IDs; never accept an LLM-created mapping."""
    from copy import deepcopy

    get_research_context()
    _, evidence, lock = _validated_results.get()
    with lock:
        if evidence_id not in evidence:
            raise ValueError(f"Unknown collected evidence ID: {evidence_id}")
        return deepcopy(evidence[evidence_id])


def validate_output_evidence(result: BaseModel, stage: str) -> list[str]:
    """Check every nested source against stage-visible collected records."""
    from projects.stock_picker.models.common import ResearchSource

    errors = []
    _, records, lock = _validated_results.get()
    with lock:
        snapshots = _validated_results.get()[0]

        def approved_values(value, field):
            if isinstance(value, BaseModel):
                if value.__class__.__name__ == "ResearchSource":
                    item = getattr(value, field)
                    return {str(item)} if item is not None else set()
                return set().union(
                    *(
                        approved_values(getattr(value, name), field)
                        for name in type(value).model_fields
                    )
                )
            if isinstance(value, (list, tuple)):
                return set().union(*(approved_values(item, field) for item in value))
            return set()

        prior_keys = (
            (
                "find_trending_companies",
                "research_financials",
                "analyze_market",
                "evaluate_risks",
            )
            if stage == "report"
            else ("find_trending_companies",)
        )
        visible_urls = set().union(
            *(approved_values(snapshots.get(key), "url") for key in prior_keys)
        )
        visible_ids = set().union(
            *(approved_values(snapshots.get(key), "evidence_id") for key in prior_keys)
        )
        allowed_stages = (
            {stage} if stage in {"discovery", "financial", "market", "risk"} else set()
        )

        def check(value):
            if isinstance(value, ResearchSource) or (
                isinstance(value, BaseModel)
                and value.__class__.__name__ == "ResearchSource"
            ):
                choices = [
                    (key, record)
                    for key, record in records.items()
                    if (
                        record["stage"] in allowed_stages
                        or key in visible_ids
                        or (value.evidence_id is None and record["url"] in visible_urls)
                    )
                    and (
                        key == value.evidence_id
                        if value.evidence_id
                        else record["url"] == str(value.url)
                    )
                ]
                if not choices:
                    errors.append(
                        f"Rejected citation {value.url or value.evidence_id}: URL was not collected for {stage}."
                    )
                    return
                key, record = choices[0]
                if value.url is not None and str(value.url) != record["url"]:
                    errors.append(
                        f"Rejected citation {value.url}: URL does not match {key}."
                    )
                    return
                by_id = value.evidence_id is not None
                if by_id:
                    from pydantic import HttpUrl

                    value.url = HttpUrl(record["url"])
                    value.title = record.get("title") or value.title
                    # Preserve actual publication metadata rather than generated dates.
                    from shared.dates import publication_date

                    value.published_date = publication_date(
                        record.get("publishedAt") or record.get("published_date")
                    )
                    from datetime import datetime

                    value.published_timestamp = (
                        datetime.fromisoformat(record["publishedAt"])
                        if record.get("publishedAt") and len(record["publishedAt"]) > 10
                        else None
                    )
                return
            if isinstance(value, BaseModel):
                for name in type(value).model_fields:
                    check(getattr(value, name))
            elif isinstance(value, (list, tuple)):
                for item in value:
                    check(item)
            elif isinstance(value, dict):
                for item in value.values():
                    check(item)

        check(result)
    return errors


def get_collected_urls() -> set[str]:
    get_research_context()
    _, records, lock = _validated_results.get()
    with lock:
        return {record["url"] for record in records.values()}


_research_futures: ContextVar[list | None] = ContextVar(
    "research_futures", default=None
)


def register_research_future(future=None):
    futures = _research_futures.get()
    if futures is None:
        raise RuntimeError("Research execution scope is required.")
    if future is not None:
        futures.append(future)


@contextmanager
def drain_research_tasks():
    """Native futures may raise before siblings finish; drain before log cleanup."""
    from concurrent.futures import wait

    try:
        yield
    finally:
        futures = _research_futures.get() or []
        if futures:
            wait(futures)


_search_usage: ContextVar[tuple | None] = ContextVar(
    "stock_picker_search_usage", default=None
)


def reserve_search(stage: str, limit: int) -> None:
    """Reserve immediately before AWS; failures count and retries never reset it."""
    from shared.execution_budget import get_execution_budget

    budget = get_execution_budget()
    if budget is not None:
        budget.raise_if_stopped()
    state = _search_usage.get()
    if state is None:
        raise RuntimeError("Research search context has not been initialized.")
    counts, lock, _ = state
    with lock:
        if counts[stage] >= limit:
            emit_activity("blocked", stage=stage)
            raise RuntimeError(
                "Search budget exhausted. Use existing evidence and disclose missing information; do not search again."
            )
        counts[stage] += 1
        emit_activity(
            "budget", stage=stage, number=counts[stage], remaining=limit - counts[stage]
        )


def search_cache(key, result=None):
    """Reuse completed lookups only inside this execution and effective policy.

    Do not hold a lock during AWS I/O or coalesce in-flight work. Reservations
    still enforce the cap even if simultaneous identical lookups both miss.
    """
    from copy import deepcopy

    state = _search_usage.get()
    if state is None:
        raise RuntimeError("Research search context has not been initialized.")
    _, lock, completed = state
    with lock:
        if result is not None:
            completed[key] = deepcopy(result)
        return deepcopy(completed.get(key))


_activity_writer: ContextVar[Callable | None] = ContextVar(
    "activity_writer", default=None
)


@contextmanager
def execution_activity(writer):
    token = _activity_writer.set(writer)
    try:
        yield
    finally:
        _activity_writer.reset(token)


def emit_activity(kind, **data):
    writer = _activity_writer.get()
    if writer:
        writer(kind, **data)


_validation_records: ContextVar[tuple | None] = ContextVar(
    "research_validation_records", default=None
)


def record_research_validation(stage, raw, issues):
    """Retain rejected originals outside approved snapshots; deduplicate revalidation."""
    import hashlib
    import json

    if not issues:
        return
    original = json.dumps(raw, default=str, sort_keys=True)
    identity = hashlib.sha256(
        (stage + original + json.dumps(issues, sort_keys=True)).encode()
    ).hexdigest()
    state = _validation_records.get()
    if state is None:
        return
    seen, lock = state
    with lock:
        if identity in seen:
            return
        seen.add(identity)
        emit_activity(
            "research_validation",
            stage=stage,
            record_id=identity,
            original_raw_json=original,
            diagnostics=issues,
        )


def publish_task_result(name, result):
    """Publish inside the native worker, after callbacks but before its Future resolves.

    A guard passing is not task completion: native callbacks/export can still fail.
    Publication failures also fail closed rather than exposing partial approvals.
    The historical research_publication notices now serve downstream tasks too.
    """
    try:
        save_validated_result(name, result)
        emit_activity("research_publication", stage=name)
    except BaseException:
        results, _, lock = _validated_results.get()
        with lock:
            results.pop(name, None)
        emit_activity("research_publication_failed", stage=name)
        raise


# Historical callers can publish research through the same completion boundary.
publish_research_result = publish_task_result


class NarrativeGenerationFailure(RuntimeError):
    """Only positively classified terminal narrative failures permit fallback."""


_narrative_attempt: ContextVar[dict | None] = ContextVar(
    "narrative_attempt", default=None
)


@contextmanager
def narrative_failure_scope():
    token = _narrative_attempt.set({"rejection": None, "errors": []})
    try:
        yield
    finally:
        _narrative_attempt.reset(token)


def narrative_rejection(error, raw=None):
    state = _narrative_attempt.get()
    if state is not None:
        state["rejection"] = error
    if error is not None:
        record_research_validation(
            "narrative",
            raw,
            [
                {
                    "action": "rejected",
                    "path": "narrative",
                    "reason": str(error),
                    "original_json": raw,
                }
            ],
        )


def record_narrative_error(error):
    """Record only typed provider/schema failures, not arbitrary application bugs."""
    from shared.execution_budget import get_execution_budget

    budget = get_execution_budget()
    if budget is not None and budget.snapshot()["stopped"]:
        return  # Do not inherit a previous schema error via exception chaining.
    from botocore.exceptions import (
        ClientError,
        ConnectionClosedError,
        ConnectTimeoutError,
        EndpointConnectionError,
        ReadTimeoutError,
    )
    from pydantic import ValidationError

    state = _narrative_attempt.get()
    if state is None:
        return
    current, seen = error, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        provider_error = isinstance(current, ClientError) and current.response.get(
            "Error", {}
        ).get("Code") in {
            "ThrottlingException",
            "ServiceUnavailableException",
            "InternalServerException",
            "ModelTimeoutException",
            "ModelErrorException",
            "ModelNotReadyException",
        }
        if provider_error or isinstance(
            current,
            (
                ConnectionClosedError,
                ConnectTimeoutError,
                EndpointConnectionError,
                ReadTimeoutError,
                ValidationError,
            ),
        ):
            state["errors"].append(error)
            record_research_validation(
                "narrative",
                None,
                [
                    {
                        "action": "rejected",
                        "path": "native_response",
                        "reason": str(error),
                        "original_json": None,
                    }
                ],
            )
            return
        current = current.__cause__ or current.__context__


def classified_narrative_error(error):
    state = _narrative_attempt.get()
    if state is None:
        return False
    current, seen = error, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if any(current is known for known in state["errors"]):
            return True
        current = current.__cause__ or current.__context__
    return False


def rejected_narrative():
    state = _narrative_attempt.get()
    return state is not None and state["rejection"] is not None


def clear_narrative_errors():
    state = _narrative_attempt.get()
    if state is not None:
        state["errors"].clear()
