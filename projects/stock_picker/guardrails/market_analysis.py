
"""CrewAI guardrail for market intelligence results."""

from typing import Any, Tuple

from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError

from projects.stock_picker.models.company import (
    CompanyDiscoveryResult,
)
from projects.stock_picker.models.market import (
    MarketAnalysisResult,
)
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import (
    validate_market_analysis,
)


def market_analysis_guardrail(
    output: TaskOutput,
) -> Tuple[bool, Any]:
    """Validate market research against trusted inputs."""

    context = get_research_context()

    discovery = CompanyDiscoveryResult.model_validate(
        get_validated_result(
            "find_trending_companies"
        ).model_dump()
    )

    try:
        if output.pydantic is not None:
            result = MarketAnalysisResult.model_validate(
                output.pydantic.model_dump()
            )
        else:
            result = MarketAnalysisResult.model_validate_json(
                output.raw
            )

    except ValidationError as exc:
        return False, (
            "Return valid market analysis JSON. "
            f"Validation errors: {exc}"
        )

    errors = validate_market_analysis(
        result=result,
        discovery=discovery,
        expected_date=context.current_date,
        expected_industry=context.industry,
        expected_news_days=context.news_days,
    )

    if errors:
        return False, "\n".join(errors)

    save_validated_result("analyze_market", result)

    return True, result
