"""Turn a run folder's own files into progress the page can show.

Everything comes from what the service already writes while it works:

- ``events.jsonl``: native CrewAI events (task started/completed/failed,
  guardrail checks) plus the model-call allowance records.
- ``activity.log``: one line per real outgoing web search, or a blocked one.
  Search *tool* events are not counted, because a tool call can be refused or
  reused without sending a search.
- ``execution_config.json``: each stage's search budget.
- ``execution_summary.json``: skipped tasks, which are not native events.
- ``01_discovery.json``: the approved company names, once Discovery passes.

Nothing is estimated: no percentages, no guessed activity, and no extra model
calls. Raw prompts, model output, search queries and error text are never
copied into the commentary; each event becomes a fixed, plain sentence.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from projects.stock_picker.ui.workflow import DISCOVERY, STEPS, Step

STEP_BY_TASK = {step.task_name: step for step in STEPS}

# The sentence shown when each step starts.
STARTED = {
    "find_trending_companies": "Confirming the company, exchange and industry behind the ticker.",
    "research_financials": "Gathering revenue, profit, debt and valuation figures.",
    "analyze_market": "Checking recent news, competitors and market position.",
    "evaluate_risks": "Looking at what could go wrong for each company.",
    "rank_companies": "Judging advantage and risk, then Python scores the evidence.",
    "generate_final_report": "Writing the report from the approved research.",
}
# activity.log names the four searching stages by these short words.
SEARCH_STAGES = {
    "discovery": "find_trending_companies",
    "financial": "research_financials",
    "market": "analyze_market",
    "risk": "evaluate_risks",
}
SEARCH_LINE = re.compile(
    r"^(\S+) \[(discovery|financial|market|risk)\] "
    r"(Outgoing AWS search #\d+|BLOCKED search)"
)
SKIP_REASONS = {
    "no_approved_companies": "the ticker couldn't be confirmed",
    "upstream_prerequisite_failed": "an earlier step didn't finish",
}


@dataclass
class Activity:
    """One commentary line. ``seconds`` counts from the start of the run."""

    seconds: float | None
    step: Step | None
    text: str


@dataclass
class Progress:
    found: bool = False  # False until the run folder exists
    statuses: dict[str, str] = field(
        default_factory=lambda: {step.task_name: "waiting" for step in STEPS}
    )
    searches: dict[str, int] = field(default_factory=dict)  # real, sent
    search_limits: dict[str, int] = field(default_factory=dict)
    failed_checks: dict[str, int] = field(default_factory=dict)
    activity: list[Activity] = field(default_factory=list)
    model_calls: int | None = None
    call_limit: int | None = None

    @property
    def total_searches(self) -> int:
        return sum(self.searches.values())

    @property
    def total_search_limit(self) -> int | None:
        return sum(self.search_limits.values()) if self.search_limits else None


def read_events(path: Path) -> list[dict]:
    """Read JSON lines tolerantly: the last line may still be half-written."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    events = []
    for line in text.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and isinstance(record.get("type"), str):
            events.append(record)
    return events


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _seconds(record: dict, start: datetime | None) -> float | None:
    try:
        return (datetime.fromisoformat(record["timestamp"]) - start).total_seconds()
    except (KeyError, TypeError, ValueError):
        return None


def approved_companies(folder: Path) -> list[str]:
    """Names and tickers from approved Discovery, e.g. ``NVIDIA (NVDA)``."""
    names = []
    for company in _read_json(folder / "01_discovery.json").get("companies", []):
        try:
            name, ticker = company["D01"]["value"], company["D02"]["value"]
        except (KeyError, TypeError):
            continue
        names.append(f"{name} ({ticker})" if ticker else str(name))
    return names


def _read_searches(folder: Path, progress: Progress, started_at) -> None:
    """Count real outgoing searches per stage, and each stage's budget."""
    configuration = _read_json(folder / "execution_config.json").get(
        "configuration", {}
    )
    for word, name in SEARCH_STAGES.items():
        limit = (configuration.get("execution") or {}).get(f"{word}_max_searches")
        if isinstance(limit, int):
            progress.search_limits[name] = limit
    try:
        lines = (folder / "activity.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        match = SEARCH_LINE.match(line)
        if match is None:
            continue
        name = SEARCH_STAGES[match[2]]
        step = STEP_BY_TASK[name]
        when = _seconds({"timestamp": match[1]}, started_at)
        if match[3].startswith("BLOCKED"):
            text = (
                f"Search limit reached for {step.label.lower()}; "
                "working with what it already collected."
            )
        else:
            count = progress.searches[name] = progress.searches.get(name, 0) + 1
            text = f"Ran web search {count} for {step.label.lower()}."
        progress.activity.append(Activity(when, step, text))


def read_progress(folder: Path | None, started_at: datetime | None = None) -> Progress:
    """Build the current picture of a run from its folder; safe to call often."""
    progress = Progress()
    if folder is None or not folder.is_dir():
        return progress
    progress.found = True
    statuses, activity = progress.statuses, progress.activity
    summary = _read_json(folder / "execution_summary.json")
    try:
        # The service's own start time; the caller's is only a fallback.
        started_at = datetime.fromisoformat(summary["started_at"])
    except (KeyError, TypeError, ValueError):
        pass
    denied = False
    for record in read_events(folder / "events.jsonl"):
        kind = record["type"]
        if kind == "llm_budget":
            budget = record.get("budget") or {}
            if isinstance(budget.get("attempted"), int):
                progress.model_calls = budget["attempted"]
            if isinstance(budget.get("limit"), int):
                progress.call_limit = budget["limit"]
            if record.get("action") == "denied" and not denied:
                denied = True
                activity.append(
                    Activity(
                        _seconds(record, started_at),
                        None,
                        "The run reached its limit of model calls. "
                        "No more model calls are allowed.",
                    )
                )
            continue
        step = STEP_BY_TASK.get(record.get("task_name"))
        if step is None:
            continue
        name, when = step.task_name, _seconds(record, started_at)
        if kind == "task_started":
            statuses[name] = "working"
            activity.append(Activity(when, step, STARTED[name]))
        elif kind == "task_completed":
            statuses[name] = "done"
            text = f"{step.label}: approved."
            if step is DISCOVERY:
                companies = approved_companies(folder)
                text = (
                    "Confirmed: " + ", ".join(companies) + "."
                    if companies
                    else "The ticker couldn't be confirmed."
                )
            activity.append(Activity(when, step, text))
        elif kind == "task_failed":
            statuses[name] = "failed"
            activity.append(Activity(when, step, f"{step.label}: stopped."))
        elif kind == "llm_guardrail_completed" and record.get("success") is False:
            progress.failed_checks[name] = progress.failed_checks.get(name, 0) + 1
            activity.append(Activity(when, step, "The answer didn't pass the checks."))
    _read_searches(folder, progress, started_at)
    # Lines come from two files: put them back in time order.
    activity.sort(key=lambda line: (line.seconds is None, line.seconds or 0))
    # Skipped tasks never start, so they appear only in the summary.
    skipped = summary.get("skipped_tasks") or {}
    for name, reason in skipped.items():
        step = STEP_BY_TASK.get(name)
        if step is not None and statuses[name] == "waiting":
            statuses[name] = "skipped"
            why = SKIP_REASONS.get(reason, "it was not needed")
            activity.append(Activity(None, step, f"{step.label}: skipped, {why}."))
    return progress
