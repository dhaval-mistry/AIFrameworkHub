"""Active closed-contract guardrail. Historical v1 adapters live only in tests."""

from projects.stock_picker.runtime_context import save_validated_result


def financial_research_guardrail(output):
    """Active closed-contract boundary; legacy validator above supports v1 replay."""
    from projects.stock_picker.models.financial import FinancialContract
    from projects.stock_picker.services.research_contracts import (
        TASKS,
        validate_research,
    )

    try:
        result = (
            FinancialContract.model_validate(output.pydantic.model_dump())
            if output.pydantic is not None
            else FinancialContract.model_validate_json(output.raw)
        )
        validate_research(result, "financial")
        save_validated_result(TASKS["financial"], result)
        return True, result
    except (ValueError, RuntimeError) as exc:
        return False, str(exc)
