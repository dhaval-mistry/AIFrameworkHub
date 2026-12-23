"""Synchronous application boundary shared by the CLI and future Gradio UI."""

from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path

from pydantic import ValidationError

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.models.report import AssembledReport, NoCompaniesFoundReport
from projects.stock_picker.runtime_context import (
    NarrativeGenerationFailure,
    ResearchContext,
    drain_research_tasks,
    emit_activity,
    get_validated_result,
    research_execution_scope,
)
from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment
from shared.execution_budget import execution_budget_scope
from shared.providers.aws.auth import check_aws_authentication
from shared.settings import WebSearchSettings

from .artifacts import execution_artifacts
from .execution_output import execution_output


def one_ticker(inputs: dict) -> dict:
    """Turn the public ``ticker`` input into the research ``tickers`` list.

    Callers name one company per run for now. Research and scoring already
    handle a list, so this is the one place that would change to allow more.
    Errors are raised as ``ValidationError`` so the CLI and UI word them like
    any other input problem.
    """
    request = dict(inputs)
    problems = []
    if "tickers" in request:
        problems.append({"type": "extra_forbidden", "loc": ("tickers",), "input": None})
    if "ticker" not in request:
        problems.append({"type": "missing", "loc": ("ticker",), "input": None})
    if problems:
        raise ValidationError.from_exception_data("StockPickerInputs", problems)
    request["tickers"] = [request.pop("ticker")]
    return request


def execute_stock_picker(
    inputs: dict | None = None,
    on_started: Callable[[Path], None] | None = None,
) -> AssembledReport | NoCompaniesFoundReport:
    """Run a fresh crew; return approved research or a Python no-company status.

    The scope surrounds loading as well as kickoff so every failure restores
    the caller's context. CrewAI still invokes the configured initialization
    callback; preflight validation does not replace that lifecycle hook.

    Failure outcomes:

    - AWS authentication runs before kickoff, so no agent starts without it.
    - Exceeding the run's model-call allowance is a technical stop, never a
      report.
    - If only the final narrative fails after native retries, a factual report
      is assembled from the approved ranking and labeled as a fallback.
    - Any other failure raises after research workers are drained; approved
      artifacts already written stay in the run directory.

    ``on_started`` is optional and the CLI leaves it out. When outputs are
    saved, it receives the new run folder before any AWS request, so a UI can
    follow that run's own files (events.jsonl, execution_summary.json) while
    this call is still working. It is only told the folder; it cannot change
    the run.
    """
    with research_execution_scope(), ExitStack() as budget_scope:
        load_environment()
        settings = StockPickerSettings.from_environment()
        budget = budget_scope.enter_context(
            execution_budget_scope(settings.max_llm_calls, emit_activity)
        )
        search_settings = WebSearchSettings.from_environment()
        # Resolve provider references only after root settings are available.
        from crewai.project.crew_loader import load_crew

        if inputs is not None and not isinstance(inputs, dict):
            raise ValueError("Stock Picker inputs must be a dictionary.")
        crew, defaults = load_crew(
            REPOSITORY_ROOT / "projects" / "stock_picker" / "crew.jsonc"
        )
        configure_crew(crew, settings)
        merged = {
            **defaults,
            "news_days": settings.news_days,
            **one_ticker(inputs or {}),
            "current_date": research_today().isoformat(),
        }
        validated = ResearchContext.model_validate(merged)
        prepared_inputs = validated.model_dump(mode="json")
        with (
            execution_artifacts(
                crew, settings, search_settings, prepared_inputs
            ) as store,
            execution_output(crew, settings, search_settings, prepared_inputs),
            drain_research_tasks(),
        ):
            if on_started is not None and store is not None:
                on_started(store.path)
            # The configured crew always uses AWS Web Search; its credential
            # chain must be valid even when a non-AWS LLM is selected.
            print("[stock-picker] AWS authentication preflight", flush=True)
            check_aws_authentication()
            print("[stock-picker] AWS authentication passed", flush=True)
            try:
                crew.kickoff(inputs=prepared_inputs)
                budget.raise_if_stopped()
            except NarrativeGenerationFailure:
                # An exhausted allowance is a technical stop, never an excuse
                # to publish an investment report as a narrative fallback.
                budget.raise_if_stopped()
                # Ranking is published only after its entire native task has
                # succeeded. Re-read current approvals; upstream invalidation
                # must block fallback just as it blocks ordinary reporting.
                import traceback

                from projects.stock_picker.models.stock_picker_input import (
                    StockPickerInput,
                )

                from .report_assembly import COMMENTARY_UNAVAILABLE, assemble_report

                ranking = get_validated_result("rank_companies")
                controlled = StockPickerInput.from_approved()
                traceback.print_exc()
                if store is not None:
                    store.checkpoint()
                fallback = assemble_report(
                    controlled,
                    ranking,
                    None,
                    requested_company_count=validated.company_count,
                    narrative_failure=COMMENTARY_UNAVAILABLE,
                )
                if store is not None:
                    store.save_factual_report(fallback)
                crew.tasks[-1]._factual_fallback = True
                emit_activity(
                    "factual_fallback",
                    stage="generate_final_report",
                    reason=fallback.narrative_failure,
                )
                return fallback
            except Exception:
                # CrewAI can wrap the original provider error after native
                # retries. Retain an unambiguous run-level exhaustion status.
                budget.raise_if_stopped()
                raise

            try:
                discovery = get_validated_result("find_trending_companies")
            except RuntimeError as exc:
                raise RuntimeError(
                    "Stock Picker completed without a guardrail-approved final report: approved Discovery is unavailable."
                ) from exc
            if not discovery.companies:
                # Native skip receipts do not create prerequisite approvals.
                # The deterministic status is separate from AssembledReport.
                status = NoCompaniesFoundReport(
                    research_date=validated.current_date,
                    tickers=validated.tickers,
                    requested_company_count=validated.company_count,
                    discovery=discovery,
                )
                if store is not None:
                    store.save_status_report(status)
                return status

            try:
                approved = get_validated_result("generate_final_report")
            except RuntimeError as exc:
                raise RuntimeError(
                    "Stock Picker completed without a guardrail-approved final report."
                ) from exc
            # The report guard already assembled the canonical Python model.
            return approved
