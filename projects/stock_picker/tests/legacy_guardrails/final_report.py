from projects.stock_picker.runtime_context import validate_output_evidence

"""CrewAI adapter preserving approved ranking facts in the final report."""

from typing import Any

from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError

from projects.stock_picker.models.ranking import StockRankingResult
from projects.stock_picker.models.report import InvestmentResearchReport
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import validate_final_report


def final_report_guardrail(output: TaskOutput) -> tuple[bool, Any]:
    """Validate against accepted ranking, not a fresh LLM/tool interpretation."""
    try:
        context = get_research_context()
    except RuntimeError:
        return (
            False,
            "Research context is missing. Restart through the configured kickoff callback.",
        )
    try:
        approved = StockRankingResult.model_validate(
            get_validated_result("rank_companies").model_dump()
        )
    except (RuntimeError, ValidationError):
        return False, (
            "No accepted ranking is available. Complete rank_companies with its guardrail "
            "before generating a report; do not fabricate a replacement ranking."
        )
    try:
        result = (
            InvestmentResearchReport.model_validate(output.pydantic.model_dump())
            if output.pydantic is not None
            else InvestmentResearchReport.model_validate_json(output.raw)
        )
    except ValidationError as exc:
        return (
            False,
            f"Return valid InvestmentResearchReport JSON. Schema errors: {exc}",
        )
    evidence_errors = validate_output_evidence(result, "report")
    if evidence_errors:
        return False, "\n".join(evidence_errors)

    errors = validate_final_report(
        result,
        approved,
        context.current_date,
        context.industry,
        context.risk_tolerance,
        context.investment_horizon,
    )
    if errors:
        return False, "\n".join(errors)
    save_validated_result("generate_final_report", result)
    return True, result
