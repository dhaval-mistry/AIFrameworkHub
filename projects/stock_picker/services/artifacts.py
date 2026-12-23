"""Local, per-run evidence files. No provider calls or business validation."""

import json
import os
import re
import sys
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from time import perf_counter, sleep
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from crewai.events.event_bus import crewai_event_bus
from crewai.events.types.agent_events import (
    AgentExecutionCompletedEvent,
    AgentExecutionErrorEvent,
    AgentExecutionStartedEvent,
)
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
)
from crewai.events.types.llm_guardrail_events import LLMGuardrailCompletedEvent
from crewai.events.types.task_events import (
    TaskCompletedEvent,
    TaskFailedEvent,
    TaskStartedEvent,
)
from crewai.events.types.tool_usage_events import (
    ToolUsageErrorEvent,
    ToolUsageFinishedEvent,
    ToolUsageStartedEvent,
)
from pydantic import BaseModel

from projects.stock_picker.runtime_context import (
    execution_activity,
    validated_result_persistence,
)
from shared.dates import research_timezone
from shared.environment import REPOSITORY_ROOT

from .activity import ActivityLog

OUTPUT_FILES = {
    "find_trending_companies": "01_discovery.json",
    "research_financials": "02_financial_research.json",
    "analyze_market": "03_market_intelligence.json",
    "evaluate_risks": "04_risk_analysis.json",
    "hybrid_scoring": "05_hybrid_scoring.json",
    "rank_companies": "05_ranking.json",
    "generate_final_report": "06_final_report.json",
}
EVENT_TYPES = (
    TaskStartedEvent,
    TaskCompletedEvent,
    TaskFailedEvent,
    ToolUsageStartedEvent,
    ToolUsageFinishedEvent,
    ToolUsageErrorEvent,
    AgentExecutionStartedEvent,
    AgentExecutionCompletedEvent,
    AgentExecutionErrorEvent,
    LLMCallStartedEvent,
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMGuardrailCompletedEvent,
)
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class ArtifactPersistenceError(RuntimeError):
    """Storage failed; stop at a task boundary without retrying paid research."""


def redact(text: str) -> str:
    """Strip terminal controls and known secret values, never dump the environment."""
    for key, value in os.environ.items():
        if len(value) >= 8 and any(
            word in key.upper()
            for word in ("SECRET", "TOKEN", "PASSWORD", "ACCESS_KEY")
        ):
            text = text.replace(value, "[REDACTED]").replace(
                json.dumps(value)[1:-1], "[REDACTED]"
            )
    text = re.sub(r"(?:AKIA|ASIA)[A-Z0-9]{16}", "[REDACTED_ACCESS_KEY]", text)
    text = re.sub(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", text)
    return ANSI.sub("", text).replace("\r", "")


def _json(value):
    return value.model_dump(mode="json") if isinstance(value, BaseModel) else str(value)


def report_markdown(report: BaseModel) -> str:
    """Render every approved field deterministically; no extra model call."""

    def lines(value, indent=0):
        prefix = "  " * indent
        if isinstance(value, dict):
            return [
                line
                for key, item in value.items()
                for line in (
                    [f"{prefix}- **{key.replace('_', ' ').title()}:**"]
                    + lines(item, indent + 1)
                )
            ]
        if isinstance(value, list):
            return [
                line
                for item in value
                for line in ([f"{prefix}-"] + lines(item, indent + 1))
            ] or [f"{prefix}None."]
        return [f"{prefix}{value if value is not None else 'Unavailable.'}"]

    if hasattr(report, "narrative"):
        from .report_assembly import report_markdown as render_contract

        return render_contract(report)
    sections = ["# Guardrail-approved Stock Picker report"]
    for key, value in report.model_dump(mode="json").items():
        sections.extend(["", f"## {key.replace('_', ' ').title()}", "", *lines(value)])
    return "\n".join(sections) + "\n"


class RunArtifacts:
    """One run directory of numbered approved outputs plus diagnostics.

    Each run gets a new timestamped directory, so earlier runs are never
    overwritten. Approved snapshots are written as they are published, which
    keeps finished work if a later task fails; files that become stale or
    unapproved are moved to ``history/`` rather than deleted. A write error is recorded instead
    of raised inside a worker (which could trigger a paid retry) and stops the
    run at the next task boundary via ``checkpoint``. Text is redacted before
    it is written; ``archive_run`` packages the directory as a ZIP.
    """

    def __init__(self, root: Path, configuration: dict, inputs: dict):
        from shared.execution_budget import get_execution_budget

        # Event callbacks may run outside the caller's ContextVar context.
        self.llm_budget = get_execution_budget()
        self.run_id = (
            datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid4().hex[:12]
        )
        self.path = root / self.run_id
        self.path.mkdir(parents=True, exist_ok=False)
        self.lock = RLock()
        self.activity = ActivityLog(self.path / "activity.log", self.lock, redact)
        self.activity.write(
            "Execution start; mode sequential with parallel research; model "
            + (", ".join(configuration.get("models", [])) or "model unavailable")
        )
        self.activity.write(
            "Research inputs: "
            + "; ".join(f"{key}={value}" for key, value in inputs.items())
        )
        self.activity.write(
            "Effective search budgets: "
            + "; ".join(
                f"{key}={value}"
                for key, value in configuration.get("execution", {}).items()
                if "max_searches" in key
            )
        )
        self.started = datetime.now(UTC)
        self.clock = perf_counter()
        self.configuration, self.inputs = configuration, inputs
        self.approved, self.errors, self.events = {}, [], []
        self.outcome, self.failure = "running", None
        self.research_quality = {}
        self.factual_fallback_generated = False
        self.status_report_available = False
        self.discovery_counts = None
        self.sequence = 0
        (self.path / "events.jsonl").touch()
        self.write_json(
            "execution_config.json",
            {
                "run_id": self.run_id,
                "configuration": configuration,
                "research_inputs": inputs,
            },
        )
        self.summary(None)

    def notice(self, kind, **data):
        """Share existing artifact lock; diagnostic records never become research."""
        with self.lock:
            if kind == "llm_budget":
                with (self.path / "events.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(
                        redact(
                            json.dumps(
                                {
                                    "type": kind,
                                    "timestamp": datetime.now(UTC).isoformat(),
                                    **data,
                                },
                                default=_json,
                            )
                        )
                        + "\n"
                    )
                    stream.flush()
            elif kind == "research_validation":
                try:
                    with (self.path / "research_validation.jsonl").open(
                        "a", encoding="utf-8"
                    ) as stream:
                        stream.write(redact(json.dumps(data, default=_json)) + "\n")
                        stream.flush()
                except (OSError, TypeError, ValueError) as exc:
                    # Do not provoke an LLM retry from native model validation.
                    self.errors.append(f"Validation diagnostics: {type(exc).__name__}")
            elif kind == "research_publication":
                self.checkpoint()
            elif kind == "research_publication_failed":
                name = data["stage"]
                self.approved.pop(name, None)
                self.research_quality.pop(name, None)
                self.activity.approved.discard(name)
                self.activity.failed_tasks.add(name)
                targets = [self.path / OUTPUT_FILES[name]]
                if name == "generate_final_report":
                    targets.append(self.path / "06_final_report.md")
                for target in targets:
                    if target.exists():
                        history = self.path / "history"
                        history.mkdir(exist_ok=True)
                        self.sequence += 1
                        target.replace(
                            history / f"{self.sequence:03d}_unapproved_{target.name}"
                        )
            self.activity.notice(kind, **data)

    def write_json(self, filename, value):
        # Atomic replacement inside a unique run; previous runs are never touched.
        target = self.path / filename
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(
            redact(json.dumps(value, indent=2, default=_json, ensure_ascii=False)),
            encoding="utf-8",
        )
        # Windows scanners/readers can briefly deny atomic replacement. Retry
        # this filesystem operation only, never the task or a paid model call.
        # Persistent/other permission faults still reach the normal checkpoint.
        for attempt in range(3):
            try:
                temporary.replace(target)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in {5, 32} or attempt == 2:
                    raise
                sleep(0.05)

    def save(self, name, result, invalidated=()):
        """Called directly by successful snapshot saves, never by event threads."""
        if name not in OUTPUT_FILES:
            return
        with self.lock:
            try:
                for old in (*invalidated, name):
                    if old in self.approved:
                        history = self.path / "history"
                        history.mkdir(exist_ok=True)
                        self.sequence += 1
                        (self.path / OUTPUT_FILES[old]).replace(
                            history / f"{self.sequence:03d}_{OUTPUT_FILES[old]}"
                        )
                        self.approved.pop(old)
                        self.research_quality.pop(old, None)
                        if old == "generate_final_report":
                            (self.path / "06_final_report.md").unlink(missing_ok=True)
                self.write_json(OUTPUT_FILES[name], result.model_dump(mode="json"))
                self.approved[name] = datetime.now(UTC).isoformat()
                if name in {"research_financials", "analyze_market", "evaluate_risks"}:
                    from .research_contracts import parameters

                    items = [
                        p for c in result.companies for p in parameters(c).values()
                    ]
                    available = sum(p.status == "AVAILABLE" for p in items)
                    quarantined = sum(
                        (p.reason or "").startswith("Python validation:") for p in items
                    )
                    self.research_quality[name] = {
                        "available": available,
                        "unknown": len(items) - available,
                        "quarantined": quarantined,
                        "data_status": "no_usable_parameters"
                        if not available
                        else "validated_with_quarantine"
                        if quarantined
                        else "validated",
                    }
                if name == "generate_final_report":
                    (self.path / "06_final_report.md").write_text(
                        redact(report_markdown(result)), encoding="utf-8"
                    )
                self.activity.snapshot(name, result, invalidated)
                if name == "find_trending_companies":
                    self.discovery_counts = {
                        "requested": len(self.inputs["tickers"]),
                        "approved": len(result.companies),
                    }
                    if (
                        self.discovery_counts["approved"]
                        < self.discovery_counts["requested"]
                    ):
                        self.activity.notice(
                            "company_shortfall", **self.discovery_counts
                        )
                self.summary(None)
            except (OSError, TypeError, ValueError) as exc:
                # Raising inside a guardrail/tool could trigger paid retries.
                # The synchronous post-task checkpoint stops before the next task.
                self.errors.append(f"{name}: {type(exc).__name__}: {redact(str(exc))}")
                print(
                    f"[stock-picker] ARTIFACT WRITE FAILED: {name}; stopping at task boundary.",
                    file=sys.stderr,
                    flush=True,
                )

    def checkpoint(self):
        if self.errors:
            raise ArtifactPersistenceError(
                "Execution artifact persistence failed; inspect the run directory. Do not repeat paid research to recover files."
            )

    def save_factual_report(self, report):
        """Persist a Python fallback without forging native task approval."""
        with self.lock:
            self.write_json("06_final_report.json", report.model_dump(mode="json"))
            (self.path / "06_final_report.md").write_text(
                redact(report_markdown(report)), encoding="utf-8"
            )
            # Set availability only after both physical files exist successfully.
            self.factual_fallback_generated = True
            self.outcome = "completed_with_factual_fallback"
            self.failure = report.narrative_failure
            self.summary(None)

    def save_status_report(self, report):
        """Persist an expected no-results status, never a research approval."""
        with self.lock:
            self.write_json("execution_status.json", report.model_dump(mode="json"))
            (self.path / "execution_status.md").write_text(
                redact(
                    f"# Stock Picker: ticker not confirmed\n\nResearch date: {report.research_date}; ticker: {', '.join(report.tickers)}.\n\nRequested: {report.requested_company_count}; approved: 0.\n\n{report.message}\n"
                ),
                encoding="utf-8",
            )
            self.status_report_available = True
            self.outcome = report.status
            self.activity.write(
                f"Deterministic status report: {self.path / 'execution_status.json'}; {self.path / 'execution_status.md'}"
            )

    def event(self, source, event):
        """Persist allowlisted native diagnostics, without reading ContextVars."""
        with self.lock:
            fields = (
                "timestamp",
                "type",
                "event_id",
                "call_id",
                "task_id",
                "task_name",
                "agent_id",
                "agent_role",
                "tool_name",
                "tool_args",
                "output",
                "response",
                "usage",
                "success",
                "error",
                "retry_count",
                "from_cache",
            )
            record = {
                key: getattr(event, key)
                for key in fields
                if getattr(event, key, None) is not None
            }
            record["timestamp"] = event.timestamp.isoformat()
            task = getattr(event, "task", None)
            if task is not None:
                record["task_id"], record["task_name"] = str(task.id), task.name
            agent = getattr(event, "agent", None) or getattr(task, "agent", None)
            if agent is not None:
                record["agent_role"] = agent.role
                record["agent_id"] = str(agent.id)
            self.events.append(record)
            self.activity.event(record)
            try:
                with (self.path / "events.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(
                        redact(json.dumps(record, default=_json, ensure_ascii=False))
                        + "\n"
                    )
                print(
                    "[native-event] "
                    + redact(json.dumps(record, default=_json, ensure_ascii=False)),
                    flush=True,
                )
            except (OSError, TypeError, ValueError) as exc:
                self.errors.append(f"Diagnostic output: {type(exc).__name__}")

    def summary(self, crew):
        # Parallel task callbacks can checkpoint together. Serialize the shared
        # temporary summary file just like snapshot and native-event writes.
        with self.lock:
            self._write_summary(crew)

    def _write_summary(self, crew):
        usage = getattr(crew, "usage_metrics", None)
        groups = {name: [] for name in OUTPUT_FILES if name != "hybrid_scoring"}
        for event in self.events:
            name = event.get("task_name")
            if name not in groups:
                name = (
                    next(
                        (
                            item.get("task_name")
                            for item in self.events
                            if item.get("task_id") == event.get("task_id")
                            and item.get("task_name") in groups
                        ),
                        None,
                    )
                    if event.get("task_id")
                    else None
                )
            if name in groups:
                groups[name].append(event)

        def counts(events):
            def tool_count(kind, word):
                return sum(
                    e["type"] == kind
                    and word in re.sub(r"[^a-z]", "", e.get("tool_name", "").lower())
                    for e in events
                )

            guardrails = [e for e in events if e["type"] == "llm_guardrail_completed"]
            calls = {
                e.get("call_id", e["event_id"]): e
                for e in events
                if e["type"] == "llm_call_completed"
            }
            usages = [
                e["usage"] for e in calls.values() if isinstance(e.get("usage"), dict)
            ]
            return {
                "web_search_tool_starts": tool_count(
                    "tool_usage_started", "awswebsearch"
                ),
                "web_search_tool_completions": tool_count(
                    "tool_usage_finished", "awswebsearch"
                ),
                "delegation_starts": tool_count(
                    "tool_usage_started", "delegateworktocoworker"
                ),
                "question_starts": tool_count(
                    "tool_usage_started", "askquestiontocoworker"
                ),
                "scoring_tool_starts": tool_count(
                    "tool_usage_started", "stockscoringtool"
                ),
                "guardrail_attempts": len(guardrails),
                "guardrail_failures": sum(
                    not e.get("success", False) for e in guardrails
                ),
                "llm_completed_calls": len(calls),
                "input_tokens_reported": sum(
                    u.get("inputTokens", u.get("prompt_tokens", 0)) or 0 for u in usages
                )
                if usages
                else None,
                "output_tokens_reported": sum(
                    u.get("outputTokens", u.get("completion_tokens", 0)) or 0
                    for u in usages
                )
                if usages
                else None,
            }

        tasks = []
        for task in getattr(crew, "tasks", []):
            duration = (
                (task.end_time - task.start_time).total_seconds()
                if task.start_time and task.end_time
                else None
            )
            tasks.append(
                {
                    "name": task.name,
                    "status": (
                        "failed"
                        if task.name in self.activity.failed_tasks
                        else "skipped"
                        if task.name in self.activity.skipped_tasks
                        else "completed"
                        if task.name in self.activity.completed_tasks
                        else "running"
                        if task.start_time
                        else "pending"
                    ),
                    "skip_reason": self.activity.skipped_tasks.get(task.name),
                    "approved": task.name in self.approved,
                    "duration_seconds": duration,
                    "guardrail_retries": task.retry_count,
                    "native_output_available": task.output is not None,
                    "observed_native_events": counts(groups.get(task.name, [])),
                }
            )
        completed = [name for name in self.approved if name != "hybrid_scoring"]
        failed = list(
            dict.fromkeys(
                e.get("task_name")
                for e in self.events
                if e["type"] == "task_failed" and e.get("task_name") in OUTPUT_FILES
            )
        )
        failed = list(dict.fromkeys([*failed, *sorted(self.activity.failed_tasks)]))
        self.write_json(
            "execution_summary.json",
            {
                "run_id": self.run_id,
                "process_id": os.getpid(),
                "started_at": self.started.isoformat(),
                "ended_at": datetime.now(UTC).isoformat()
                if self.outcome != "running"
                else None,
                "duration_seconds": round(perf_counter() - self.clock, 3),
                "outcome": self.outcome,
                "llm_call_budget": self.llm_budget.snapshot()
                if self.llm_budget
                else None,
                "configuration": self.configuration,
                "research_inputs": self.inputs,
                "completed_guardrail_tasks": completed,
                "completed_tasks": sorted(
                    self.activity.completed_tasks - self.activity.failed_tasks
                ),
                "skipped_tasks": self.activity.skipped_tasks.copy(),
                "discovery_counts": self.discovery_counts,
                "status_report_available": self.status_report_available,
                "failed_tasks": failed,
                "tasks": tasks,
                "approved_outputs": self.approved,
                "research_quality": self.research_quality,
                "final_report_available": "generate_final_report" in self.approved
                or self.factual_fallback_generated,
                "ai_narrative_available": "generate_final_report" in self.approved,
                "factual_fallback_generated": self.factual_fallback_generated,
                "failure_reason": self.failure,
                "persistence_errors": self.errors,
                "python_scoring_invocations": self.activity.scoring_calls,
                "native_token_usage": usage.model_dump()
                if isinstance(usage, BaseModel)
                else None,
                "observed_native_events": counts(self.events),
                "metrics_note": "Durations are measured. Native event counts are available in events.jsonl; task attribution may require timestamp correlation. Missing metrics are unavailable, not zero. Native token totals can duplicate shared model counters; not AWS billing.",
                "termination_note": "Forced process termination may leave this summary running; approved files already flushed remain available. history files are superseded, not current approvals.",
            },
        )


class _Tee:
    encoding = "utf-8"

    def __init__(self, parent, stream, lock):
        self.parent, self.stream, self.lock = parent, stream, lock

    def write(self, text):
        with self.lock:
            clean = redact(text)
            self.stream.write(clean)
            self.stream.flush()
            self.parent.write(clean)
        return len(text)

    def flush(self):
        self.stream.flush()
        self.parent.flush()

    def isatty(self):
        return False


@contextmanager
def execution_artifacts(crew, settings, search_settings, inputs):
    """Install temporary synchronous persistence and native diagnostic hooks."""
    if not settings.save_outputs:
        yield None
        return
    root = settings.output_dir.expanduser()
    if not root.is_absolute():
        root = REPOSITORY_ROOT / root
    store = RunArtifacts(
        root,
        {
            "execution": settings.model_dump(mode="json"),
            "web_search": search_settings.model_dump(),
            "research_timezone": research_timezone().key,
            "execution_mode": getattr(
                getattr(crew, "process", None), "value", "unavailable"
            ),
            "models": sorted(
                {
                    str(getattr(agent.llm, "model", "unavailable"))
                    for agent in getattr(crew, "agents", [])
                }
            ),
        },
        inputs,
    )
    print(f"[stock-picker] execution artifacts: {store.path}", flush=True)
    callbacks = [(task, task.callback) for task in crew.tasks]
    # Native callbacks run after guardrails in the task's execution context.
    for task, previous in callbacks:

        def callback(output, previous=previous):
            store.checkpoint()
            # Native Task sets end_time before callbacks. Retain measured
            # completed-task timings even if the process is killed later.
            store.summary(crew)
            if previous is not None:
                previous(output)

        task.callback = callback
    with ExitStack() as stack:
        stream = stack.enter_context(
            (store.path / "execution.log").open("a", encoding="utf-8")
        )
        stack.enter_context(redirect_stdout(_Tee(sys.stdout, stream, store.lock)))
        stack.enter_context(redirect_stderr(_Tee(sys.stderr, stream, store.lock)))
        stack.enter_context(validated_result_persistence(store.save))
        stack.enter_context(execution_activity(store.notice))
        for kind in EVENT_TYPES:
            crewai_event_bus.on(kind)(store.event)
        try:
            yield store
            store.checkpoint()
            if store.outcome == "running":
                store.outcome = "succeeded"
        except BaseException as exc:
            from shared.execution_budget import LLMBudgetExceeded

            store.outcome = (
                "interrupted"
                if isinstance(exc, KeyboardInterrupt)
                else "budget_exhausted"
                if isinstance(exc, LLMBudgetExceeded)
                else "failed"
            )
            store.failure = redact(f"{type(exc).__name__}: {exc}")
            # Record a handled exit before event draining and summary writes.
            # A hard kill can still leave only the last running checkpoint.
            try:
                store.activity.write(
                    f"Handled execution exit: {store.outcome}. {store.failure}"
                )
            except OSError:
                pass  # Diagnostic I/O must not replace the original exception.
            raise
        finally:
            try:
                crewai_event_bus.flush()
            finally:
                for kind in EVENT_TYPES:
                    crewai_event_bus.off(kind, store.event)
                for task, previous in callbacks:
                    task.callback = previous
                if store.outcome in {"failed", "interrupted", "budget_exhausted"}:
                    started = {
                        e.get("task_name")
                        for e in store.events
                        if e["type"] == "task_started"
                    }
                    # Only classify never-started tasks after every worker has
                    # drained. A running sibling is not a skipped task.
                    for task in crew.tasks:
                        if (
                            task.name not in started
                            and task.name not in store.activity.skipped_tasks
                        ):
                            store.activity.notice(
                                "task_skipped",
                                stage=task.name,
                                reason="upstream_prerequisite_failed",
                            )
                store.summary(crew)
                store.activity.finish(
                    store.outcome,
                    store.approved,
                    store.failure,
                    factual_fallback=store.factual_fallback_generated,
                )
                store.activity.write(
                    f"Total local duration {perf_counter() - store.clock:.3f} seconds"
                )


def archive_run(directory: Path) -> Path:
    """Sanitize all generated text, then bundle a manifest; no paid requests."""
    directory = directory.resolve()
    summary = json.loads(
        (directory / "execution_summary.json").read_text(encoding="utf-8")
    )
    files = sorted(
        p
        for p in directory.rglob("*")
        if p.is_file()
        and p.name != "MANIFEST.json"
        and p.suffix in {".json", ".jsonl", ".md", ".log"}
    )
    for path in files:
        path.write_text(redact(path.read_text(encoding="utf-8")), encoding="utf-8")
    skipped = summary.get("skipped_tasks", {})
    intentional = {
        filename: skipped.get(name, skipped.get("rank_companies"))
        for name, filename in OUTPUT_FILES.items()
        if name in skipped or (name == "hybrid_scoring" and "rank_companies" in skipped)
    }
    if "generate_final_report" in skipped:
        intentional["06_final_report.md"] = skipped["generate_final_report"]
    manifest = {
        "run_id": summary["run_id"],
        "outcome": summary["outcome"],
        "completed": list(summary["approved_outputs"]),
        "failed": summary["failed_tasks"],
        "skipped": skipped,
        "intentionally_not_produced": intentional,
        "status_report_available": summary.get("status_report_available", False),
        "factual_fallback_generated": summary.get("factual_fallback_generated", False),
        "ai_narrative_available": summary.get("ai_narrative_available", False),
        "interrupted": summary["outcome"] == "interrupted",
        "unavailable": [
            filename
            for name, filename in OUTPUT_FILES.items()
            if name not in summary["approved_outputs"]
            and filename not in intentional
            and not (
                name == "generate_final_report"
                and summary.get("factual_fallback_generated")
            )
        ]
        + (
            []
            if summary["final_report_available"] or "06_final_report.md" in intentional
            else ["06_final_report.md"]
        ),
        "files": [
            {"path": p.relative_to(directory).as_posix(), "bytes": p.stat().st_size}
            for p in files
        ],
        "sanitization": "Known environment secret values, AWS access IDs, bearer tokens and terminal controls removed. No environment dump included. History files are superseded approvals.",
    }
    (directory / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    archive = directory.with_suffix(".zip")
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as bundle:
        for path in [*files, directory / "MANIFEST.json"]:
            bundle.write(path, path.relative_to(directory))
    return archive
