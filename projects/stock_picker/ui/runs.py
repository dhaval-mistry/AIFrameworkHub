"""One research run at a time, kept on the server so it outlives the page.

``execute_stock_picker`` blocks until the run ends, so it runs in a worker
thread and the page only reads the state kept here. Leaving the room, reloading
or opening a second tab never starts, repeats or stops a run.

Why only one: the service redirects process-wide stdout/stderr and registers
handlers on the global CrewAI event bus, so two runs at once would mix their
logs and events. There is no cancel, because requests already sent to AWS
cannot be taken back.

Nothing here imports Gradio, so the run logic can be tested on its own.
"""

import json
import sys
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

from pydantic import ValidationError

from shared.execution_budget import LLMBudgetExceeded
from shared.providers.aws.auth import AWSAuthenticationError

# Shown for every failure: what happened to paid work, and what a retry costs.
FAILURE_NOTE = (
    "No approved report was produced. Any research completed before the problem "
    "was saved. Starting again will make new paid calls."
)


def _saved_outcome(folder: Path | None) -> str | None:
    """The outcome the service wrote to execution_summary.json, if readable."""
    try:
        return json.loads(
            (folder / "execution_summary.json").read_text(encoding="utf-8")
        ).get("outcome")
    except (OSError, TypeError, ValueError, AttributeError):
        return None


class RunInProgress(RuntimeError):
    """A second start while a run is working; the service is not called."""


@dataclass
class Run:
    """What the page needs to know about one run. Written only by its worker."""

    inputs: dict
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    clock: float = field(default_factory=monotonic)
    folder: Path | None = None  # Set by on_started, before any AWS request.
    finished: float | None = None  # monotonic time when the worker ended
    result: object | None = None  # AssembledReport or NoCompaniesFoundReport
    failure: str | None = None  # "budget", "auth", "invalid" or "error"
    failure_message: str | None = None  # Plain text, safe to show
    dismissed: bool = False  # The visitor chose "New research"

    @property
    def running(self) -> bool:
        return self.finished is None

    @property
    def outcome(self) -> str:
        """running, report, factual, no_companies or failed."""
        if self.running:
            return "running"
        if self.failure is not None or self.result is None:
            return "failed"
        if getattr(self.result, "status", None) == "no_companies_found":
            return "no_companies"
        if getattr(self.result, "report_mode", None) == "factual_fallback":
            return "factual"
        return "report"

    def elapsed(self) -> float:
        return (
            self.finished if self.finished is not None else monotonic()
        ) - self.clock


def describe_failure(error: BaseException) -> tuple[str, str]:
    """Map an exception to a kind and a message, worded like ``run.py``.

    No traceback, settings or provider text is shown, except the AWS sign-in
    message, which the service already writes to be safe for display.
    """
    if isinstance(error, LLMBudgetExceeded):
        return "budget", (
            "The run used up its allowance of model calls before it could finish, "
            "so it stopped."
        )
    if isinstance(error, AWSAuthenticationError):
        return "auth", f"AWS sign-in failed before any research started. {error}"
    if isinstance(error, ValidationError):
        issues = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors(include_input=False)
        )
        return "invalid", f"The research inputs were not accepted: {issues}"
    return "error", f"The run stopped because of an error ({type(error).__name__})."


class RunManager:
    """Holds the latest run and starts new ones, one at a time.

    ``execute`` defaults to the real service. Tests pass a fake with the same
    signature: ``execute(inputs, on_started=callback)``.
    """

    def __init__(self, execute: Callable | None = None):
        self._execute = execute
        self._lock = threading.Lock()
        self.current: Run | None = None

    def start(self, inputs: dict) -> Run:
        """Start a run in a worker thread; refuse if one is still working."""
        with self._lock:
            if self.current is not None and self.current.running:
                raise RunInProgress("A research run is already in progress.")
            run = Run(inputs=dict(inputs))
            self.current = run
        threading.Thread(
            target=self._work, args=(run,), name="stock-picker-run", daemon=True
        ).start()
        return run

    def dismiss(self) -> None:
        """Hide a finished run so the page shows the form again. Kept on disk."""
        with self._lock:
            if self.current is not None and not self.current.running:
                self.current.dismissed = True

    def visible_run(self) -> Run | None:
        """The run the page should show: working, or finished and not dismissed."""
        run = self.current
        return run if run is not None and not run.dismissed else None

    def _work(self, run: Run) -> None:
        execute = self._execute
        if execute is None:
            # Imported here so opening the page never loads the crew.
            from projects.stock_picker.services.execution import execute_stock_picker

            execute = execute_stock_picker

        def on_started(folder: Path) -> None:
            run.folder = Path(folder)

        try:
            run.result = execute(run.inputs, on_started=on_started)
            if run.result is None:
                run.failure = "error"
                run.failure_message = "The run ended without returning a report."
        except Exception as error:  # noqa: BLE001 - every failure must end the run
            run.failure, run.failure_message = describe_failure(error)
            if run.failure == "error" and _saved_outcome(run.folder) == (
                "budget_exhausted"
            ):
                # The run's own summary is the authority if an error got wrapped.
                run.failure, run.failure_message = describe_failure(LLMBudgetExceeded())
            # Full details go to the server console only, never to the page.
            # sys.__stderr__, not logging: a log handler created during a run
            # can still hold that run's redirected stream, closed by now.
            if sys.__stderr__ is not None:
                print("Stock Picker run failed:", file=sys.__stderr__)
                traceback.print_exc(file=sys.__stderr__)
        finally:
            # Set last, so the page never sees "finished" without a result.
            run.finished = monotonic()


# The one manager for this server process. All pages read the same run.
manager = RunManager()
