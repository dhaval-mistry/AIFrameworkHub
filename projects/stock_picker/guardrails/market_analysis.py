"""Active closed-contract guardrail. Historical v1 adapters live only in tests."""

from projects.stock_picker.runtime_context import save_validated_result


def market_analysis_guardrail(output):
    """Active closed-contract boundary; legacy validator above supports v1 replay."""
    from projects.stock_picker.models.market import MarketContract
    from projects.stock_picker.services.research_contracts import (
        TASKS,
        validate_research,
    )

    try:
        result = (
            MarketContract.model_validate(output.pydantic.model_dump())
            if output.pydantic is not None
            else MarketContract.model_validate_json(output.raw)
        )
        validate_research(result, "market")
        save_validated_result(TASKS["market"], result)
        return True, result
    except (ValueError, RuntimeError) as exc:
        return False, str(exc)
