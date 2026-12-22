"""Atomic admission to native inference handlers, not an AWS billing ceiling."""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock


class LLMBudgetExceeded(RuntimeError):
    """A run attempted more inference handlers than its configured allowance."""


class ExecutionBudget:
    """Copied worker contexts share this holder; reservations are never refunded.

    An attempted call means entry into a native inference handler. Local request
    preparation and schema validation can fail there without a billable request.
    SDK-internal HTTP retries are outside this counter.
    """

    def __init__(self, limit, observer=None):
        if type(limit) is not int or limit < 0:
            raise ValueError("LLM call limit must be a non-negative integer.")
        self.limit, self.observer = limit, observer
        self.lock = Lock()
        self.records = []
        self.denied = 0
        self.diagnostic_failures = 0
        self.stopped = False

    def snapshot(self, *, include_calls=True):
        with self.lock:
            records = self.records
            attempted = sum(r["state"] != "reserved" for r in records)
            completed = sum(r["state"] == "completed" for r in records)
            failed = sum(r["state"] == "failed" for r in records)
            return {
                "limit": self.limit,
                "reserved": len(records),
                "attempted": attempted,
                "completed": completed,
                "failed": failed,
                "in_flight": attempted - completed - failed,
                "unattempted": len(records) - attempted,
                "denied": self.denied,
                "diagnostic_failures": self.diagnostic_failures,
                "remaining": self.limit - len(records),
                "stopped": self.stopped,
                **(
                    {"calls": [dict(record) for record in records]}
                    if include_calls
                    else {}
                ),
                "scope": "Native inference-handler admissions; not HTTP retries, tokens or billing.",
            }

    def _notify(self, action, **data):
        # Never call storage while holding the budget lock: artifact summaries
        # take their own lock before reading this snapshot.
        if self.observer is not None:
            try:
                self.observer(
                    "llm_budget",
                    action=action,
                    **data,
                    budget=self.snapshot(include_calls=False),
                )
            except Exception:  # noqa: BLE001 - observers must not affect inference
                # Logging cannot change the outcome of an admitted call or denial.
                with self.lock:
                    self.diagnostic_failures += 1

    def raise_if_stopped(self):
        with self.lock:
            stopped = self.stopped
        if stopped:
            raise LLMBudgetExceeded(
                f"Execution LLM-call allowance exhausted (limit {self.limit})."
            )

    @contextmanager
    def attempt(self, stage, route):
        with self.lock:
            denied = self.stopped or len(self.records) >= self.limit
            if denied:
                self.stopped = True
                self.denied += 1
            else:
                record = {
                    "id": len(self.records) + 1,
                    "stage": stage,
                    "route": route,
                    "state": "reserved",
                }
                self.records.append(record)
        if denied:
            self._notify("denied", stage=stage, route=route)
            self.raise_if_stopped()
        self._notify("reserved", stage=stage, route=route, call_id=record["id"])
        with self.lock:
            record["state"] = "attempted"
        try:
            yield
        except BaseException as exc:
            with self.lock:
                record.update(state="failed", error_type=type(exc).__name__)
            self._notify("failed", stage=stage, call_id=record["id"])
            raise
        else:
            with self.lock:
                record["state"] = "completed"
            self._notify("completed", stage=stage, call_id=record["id"])


_budget = ContextVar("execution_llm_budget", default=None)


def get_execution_budget():
    """Return the active run's budget, or None outside a budgeted run."""
    return _budget.get()


@contextmanager
def execution_budget_scope(limit, observer=None):
    """Bind one shared model-call allowance for a whole run.

    Async research workers copy this ContextVar, so all agents, retries and
    conversions draw from the same atomic counter (default 24 per run).
    """
    budget = ExecutionBudget(limit, observer)
    token = _budget.set(budget)
    try:
        yield budget
    finally:
        _budget.reset(token)
