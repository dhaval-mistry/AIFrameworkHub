from projects.stock_picker.runtime_context import validate_output_evidence

"""CrewAI guardrail for company risk assessments."""

from typing import Any

from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError

from projects.stock_picker.models.company import (
    CompanyDiscoveryResult,
)
from projects.stock_picker.models.risk import (
    RiskAnalysisResult,
)
from projects.stock_picker.runtime_context import (
    get_collected_urls,
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import (
    validate_risk_analysis,
    validate_risk_citations,
)


def risk_analysis_guardrail(
    output: TaskOutput,
) -> tuple[bool, Any]:
    """Validate risk assessments against approved companies."""

    context = get_research_context()

    discovery = CompanyDiscoveryResult.model_validate(
        get_validated_result("find_trending_companies").model_dump()
    )

    try:
        if output.pydantic is not None:
            result = RiskAnalysisResult.model_validate(output.pydantic.model_dump())
        else:
            result = RiskAnalysisResult.model_validate_json(output.raw)

    except ValidationError as exc:
        return False, (f"Return valid risk analysis JSON. Validation errors: {exc}")

    evidence_errors = validate_output_evidence(result, "risk")
    if evidence_errors:
        return False, "\n".join(evidence_errors)

    errors = validate_risk_analysis(
        result=result,
        discovery=discovery,
        expected_date=context.current_date,
        expected_industry=context.industry,
    )

    errors.extend(validate_risk_citations(result, get_collected_urls()))

    if errors:
        return False, "\n".join(errors)

    save_validated_result("evaluate_risks", result)

    return True, result
