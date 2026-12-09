"""Thin CrewAI adapter: trusted research in, hybrid scores out."""

from crewai.tools import BaseTool
from crewai.types.callback import SerializableCallable
from pydantic import BaseModel, ConfigDict, Field

from projects.stock_picker.models.company import CompanyDiscoveryResult
from projects.stock_picker.models.financial import FinancialResearchResult
from projects.stock_picker.models.market import MarketAnalysisResult
from projects.stock_picker.models.ranking import CompanyQualitativeAssessment
from projects.stock_picker.models.risk import RiskAnalysisResult
from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
    save_validated_result,
)
from projects.stock_picker.services.hybrid_scoring import rank_hybrid_companies


class ScoringToolInput(BaseModel):
    """The LLM can supply judgments, never financial metrics or totals."""

    model_config = ConfigDict(extra="forbid")
    companies: list[CompanyQualitativeAssessment] = Field(
        description="Two qualitative assessments per company, using accepted research URLs."
    )


def never_cache_scoring(_arguments=None, _result=None) -> bool:
    """Identical arguments can refer to different execution-local research."""
    return False


class StockScoringTool(BaseTool):
    """Combine qualitative judgments with financial snapshots held by Python."""

    name: str = "Stock Scoring Tool"
    description: str = (
        "Provide ticker, competitive_advantage and risk_profile assessments only. "
        "Each assessment needs score (0-100), explanation, evidence_urls from "
        "validated market/risk research, and limitations. Python retrieves "
        "approved financials, calculates financial/growth/valuation scores and "
        "weighted totals, ranks eligible companies and discloses exclusions. "
        "Never submit financial metrics, quantitative scores, totals or ranks. "
        "Higher risk_profile means lower assessed risk."
    )
    args_schema: type[BaseModel] = ScoringToolInput
    cache_function: SerializableCallable = never_cache_scoring

    def _run(self, companies: list[CompanyQualitativeAssessment]) -> str:
        """Resolve execution-local facts; keep business calculations reusable."""
        inputs = ScoringToolInput(companies=companies)
        context = get_research_context()
        # Canonical models also accept snapshots loaded via JSONC short imports.
        discovery = CompanyDiscoveryResult.model_validate(
            get_validated_result("find_trending_companies").model_dump()
        )
        financials = FinancialResearchResult.model_validate(
            get_validated_result("research_financials").model_dump()
        )
        market = MarketAnalysisResult.model_validate(
            get_validated_result("analyze_market").model_dump()
        )
        risks = RiskAnalysisResult.model_validate(
            get_validated_result("evaluate_risks").model_dump()
        )
        if any(
            research.research_date != context.current_date
            or research.industry.strip().casefold()
            != context.industry.strip().casefold()
            for research in (discovery, financials, market, risks)
        ):
            raise ValueError(
                "Stored research must match the current execution date and industry."
            )
        if {c.ticker.strip().upper() for c in discovery.companies} != {
            c.ticker.strip().upper() for c in financials.companies
        }:
            raise ValueError("Financial companies must match approved discovery.")
        result = rank_hybrid_companies(financials, market, risks, inputs.companies)
        # The latest successful tool execution wins. Failed executions never
        # reach this save; successful saves invalidate older rank/report approvals.
        save_validated_result("hybrid_scoring", result)
        return result.model_dump_json()
