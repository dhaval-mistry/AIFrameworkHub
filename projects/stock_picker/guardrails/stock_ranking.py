"""CrewAI adapter protecting the latest successful hybrid-scoring snapshot."""

from typing import Any

from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError

from projects.stock_picker.models.ranking import HybridScoringResult, StockRankingResult
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import validate_stock_ranking


def stock_ranking_guardrail(output: TaskOutput) -> tuple[bool, Any]:
    """Reject missing authority or changed results; never recalculate scores."""
    try:
        context = get_research_context()
    except RuntimeError:
        return (
            False,
            "Research context is missing. Restart through the configured kickoff callback.",
        )
    try:
        authoritative = HybridScoringResult.model_validate(
            get_validated_result("hybrid_scoring").model_dump()
        )
    except (RuntimeError, ValidationError):
        return False, (
            "No valid authoritative scoring result is available. Use Stock Scoring Tool "
            "successfully in this execution, then copy its latest scores, order and exclusions."
        )
    try:
        result = (
            StockRankingResult.model_validate(output.pydantic.model_dump())
            if output.pydantic is not None
            else StockRankingResult.model_validate_json(output.raw)
        )
    except ValidationError as exc:
        return False, f"Return valid StockRankingResult JSON. Schema errors: {exc}"
    errors = validate_stock_ranking(
        result,
        authoritative,
        context.current_date,
        context.industry,
        context.risk_tolerance,
        context.investment_horizon,
    )
    if errors:
        return False, "\n".join(errors)
    save_validated_result("rank_companies", result)
    return True, result
