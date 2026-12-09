"""Synchronous application boundary shared by the CLI and future Gradio UI."""

from projects.stock_picker.models.report import InvestmentResearchReport
from projects.stock_picker.runtime_context import (
    ResearchContext,
    get_validated_result,
    research_execution_scope,
)
from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment


def execute_stock_picker(inputs: dict | None = None) -> InvestmentResearchReport:
    """Run a fresh crew and return only its guardrail-approved report.

    The scope surrounds loading as well as kickoff so every failure restores
    the caller's context. CrewAI still invokes the configured initialization
    callback; preflight validation does not replace that lifecycle hook.
    """
    with research_execution_scope():
        load_environment()
        # Resolve provider references only after root settings are available.
        from crewai.project.crew_loader import load_crew

        if inputs is not None and not isinstance(inputs, dict):
            raise ValueError("Stock Picker inputs must be a dictionary.")
        crew, defaults = load_crew(
            REPOSITORY_ROOT / "projects" / "stock_picker" / "crew.jsonc"
        )
        merged = {
            **defaults,
            **(inputs or {}),
            "current_date": research_today().isoformat(),
        }
        validated = ResearchContext.model_validate(merged)
        crew.kickoff(inputs=validated.model_dump(mode="json"))

        try:
            approved = get_validated_result("generate_final_report")
        except RuntimeError as exc:
            raise RuntimeError(
                "Stock Picker completed without a guardrail-approved final report."
            ) from exc
        # JSONC Python references can import the same model under a short module
        # name. Revalidate its data into the application's canonical model class.
        return InvestmentResearchReport.model_validate(approved.model_dump())
