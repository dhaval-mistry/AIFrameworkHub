"""Thin CrewAI adapter: trusted research in, hybrid scores out."""

from crewai.tools import BaseTool
from crewai.types.callback import SerializableCallable
from pydantic import BaseModel, ConfigDict, Field

from projects.stock_picker.models.ranking import QualitativeJudgment, RankingAnalysis
from projects.stock_picker.models.stock_picker_input import StockPickerInput
from projects.stock_picker.runtime_context import (
    emit_activity,
    get_validated_result,
    save_scoring_result,
)
from projects.stock_picker.services.contract_scoring import score_research

APPROVED_RANKING_MESSAGE = (
    "Ranking is already approved. Use the existing approved ranking to generate "
    "the final report. Do not recalculate scores."
)


class ScoringToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    companies: list[QualitativeJudgment]
    analysis: str = Field(min_length=1)


def never_cache_scoring(_arguments=None, _result=None):
    return False


class StockScoringTool(BaseTool):
    """Python-owned adapter; not assigned to the LLM on the fixed-contract workflow."""

    name: str = "Stock Scoring Tool"
    description: str = (
        "Score approved research using only two qualitative judgments per company."
    )
    args_schema: type[BaseModel] = ScoringToolInput
    cache_function: SerializableCallable = never_cache_scoring

    def _run(self, companies, analysis="Approved structured analysis"):
        try:
            get_validated_result("rank_companies")
        except RuntimeError:
            pass
        else:
            emit_activity("scoring_reused")
            return APPROVED_RANKING_MESSAGE
        inputs = StockPickerInput.from_approved()
        judgments = RankingAnalysis(companies=companies, analysis=analysis)
        from projects.stock_picker.config import StockPickerSettings

        emit_activity("scoring")
        result = score_research(
            inputs,
            judgments,
            StockPickerSettings.from_environment().minimum_scoring_coverage,
        )
        if not save_scoring_result(result):
            return APPROVED_RANKING_MESSAGE
        return result.model_dump_json()
