"""Synchronous application boundary shared by the CLI and future Gradio UI."""

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.models.report import InvestmentResearchReport
from projects.stock_picker.runtime_context import (
    ResearchContext,
    drain_research_tasks,
    get_validated_result,
    research_execution_scope,
)
from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment
from shared.providers.aws.auth import check_aws_authentication
from shared.settings import WebSearchSettings

from .artifacts import execution_artifacts
from .execution_output import execution_output


def execute_stock_picker(inputs: dict | None = None) -> InvestmentResearchReport:
    """Run a fresh crew and return only its guardrail-approved report.

    The scope surrounds loading as well as kickoff so every failure restores
    the caller's context. CrewAI still invokes the configured initialization
    callback; preflight validation does not replace that lifecycle hook.
    """
    with research_execution_scope():
        load_environment()
        settings = StockPickerSettings.from_environment()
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
            "company_count": settings.company_count,
            "news_days": settings.news_days,
            **(inputs or {}),
            "current_date": research_today().isoformat(),
        }
        validated = ResearchContext.model_validate(merged)
        prepared_inputs = validated.model_dump(mode="json")
        with (
            execution_artifacts(crew, settings, search_settings, prepared_inputs),
            execution_output(crew, settings, search_settings, prepared_inputs),
            drain_research_tasks(),
        ):
            # The configured crew always uses AWS Web Search; its credential
            # chain must be valid even when a non-AWS LLM is selected.
            print("[stock-picker] AWS authentication preflight", flush=True)
            check_aws_authentication()
            print("[stock-picker] AWS authentication passed", flush=True)
            crew.kickoff(inputs=prepared_inputs)

            try:
                approved = get_validated_result("generate_final_report")
            except RuntimeError as exc:
                raise RuntimeError(
                    "Stock Picker completed without a guardrail-approved final report."
                ) from exc
            # Canonicalize JSONC's possible short-module model identity.
            return InvestmentResearchReport.model_validate(approved.model_dump())
