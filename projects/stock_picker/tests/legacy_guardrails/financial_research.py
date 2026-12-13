from projects.stock_picker.runtime_context import validate_output_evidence

"""CrewAI guardrail for financial research results."""

from typing import Any

from crewai.tasks.task_output import TaskOutput
from pydantic import ValidationError

from projects.stock_picker.models.company import (
    CompanyDiscoveryResult,
)
from projects.stock_picker.models.financial import (
    FinancialResearchResult,
)
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.validation import (
    validate_financial_research,
)


def financial_research_guardrail(
    output: TaskOutput,
) -> tuple[bool, Any]:
    """Validate financial research against approved companies."""

    # Retrieve trusted runtime inputs.
    context = get_research_context()

    # Retrieve the validated result from the previous task.
    discovery = get_validated_result("find_trending_companies")

    # Convert to our canonical business model.
    discovery = CompanyDiscoveryResult.model_validate(discovery.model_dump())

    try:
        # Support both raw JSON and existing structured output.
        if output.pydantic is not None:
            result = FinancialResearchResult.model_validate(
                output.pydantic.model_dump()
            )
        else:
            result = FinancialResearchResult.model_validate_json(output.raw)

    except ValidationError as exc:
        return False, (
            "Return valid JSON matching the financial "
            f"research schema. Validation errors: {exc}"
        )

    # Execute framework-independent business validation.
    evidence_errors = validate_output_evidence(result, "financial")
    if evidence_errors:
        return False, "\n".join(evidence_errors)

    errors = validate_financial_research(
        result=result,
        discovery=discovery,
        expected_date=context.current_date,
        expected_industry=context.industry,
    )

    if errors:
        return False, "\n".join(errors)

    # Store only successfully validated research.
    save_validated_result(
        "research_financials",
        result,
    )

    return True, result
