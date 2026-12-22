"""Ranking: the LLM supplies two qualitative judgments per company; Python
scores them with the approved research and returns the authoritative result.
"""

from projects.stock_picker.runtime_context import (
    get_validated_result,
)


def stock_ranking_guardrail(output):
    """Assemble authoritative Python output without a second LLM conversion."""
    try:
        from projects.stock_picker.models.ranking import (
            ContractScoringResult,
            RankingAnalysis,
        )
        from projects.stock_picker.tools.scoring_tool import StockScoringTool

        result = (
            RankingAnalysis.model_validate(output.pydantic.model_dump())
            if output.pydantic is not None
            else RankingAnalysis.model_validate_json(output.raw)
        )
        from projects.stock_picker.models.stock_picker_input import StockPickerInput
        from projects.stock_picker.services.contract_scoring import validate_analysis

        validate_analysis(StockPickerInput.from_approved(), result)
        StockScoringTool()._run(result.companies, result.analysis)
        approved = ContractScoringResult.model_validate(
            get_validated_result("hybrid_scoring").model_dump()
        )
        # CrewAI accepts a complete TaskOutput. Supplying pydantic explicitly
        # prevents native export from asking an LLM to copy assembled fields.
        return True, output.model_copy(
            update={
                "raw": approved.model_dump_json(),
                "pydantic": approved,
                "json_dict": None,
            }
        )
    except (ValueError, RuntimeError) as exc:
        return False, str(exc)
