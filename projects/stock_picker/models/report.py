"""Structured output models for the final research report."""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from .common import ResearchSource, StrictContract
from .company import DiscoveryContract
from .ranking import ContractScoringResult
from .stock_picker_input import StockPickerInput


class ReportNarrative(StrictContract):
    executive_summary: str = Field(min_length=1)
    industry_outlook: str = Field(min_length=1)
    financial_analysis: str = Field(min_length=1)
    market_analysis: str = Field(min_length=1)
    risk_analysis: str = Field(min_length=1)
    expert_conclusion: str = Field(min_length=1)
    evidence_ids: list[str]


class AssembledReport(StrictContract):
    research_date: date
    industry: str
    research: StockPickerInput
    narrative: ReportNarrative | None
    report_mode: Literal["ai_narrative", "factual_fallback"] = "ai_narrative"
    narrative_status: Literal["generated", "unavailable"] = "generated"
    narrative_failure: str | None = None

    @model_validator(mode="after")
    def commentary_mode(self):
        if self.report_mode == "ai_narrative":
            if (
                self.narrative is None
                or self.narrative_status != "generated"
                or self.narrative_failure is not None
            ):
                raise ValueError("Normal report requires genuine validated narrative.")
        elif (
            self.narrative is not None
            or self.narrative_status != "unavailable"
            or not self.narrative_failure
        ):
            raise ValueError(
                "Factual fallback requires unavailable commentary and a failure disclosure."
            )
        return self

    ranking: ContractScoringResult
    sources: list[ResearchSource]
    research_limitations: list[str]


class NoCompaniesFoundReport(StrictContract):
    """Expected no-results status, never a fabricated investment report."""

    status: Literal["no_companies_found"] = "no_companies_found"
    research_date: date
    tickers: list[str]
    requested_company_count: int
    approved_company_count: Literal[0] = 0
    discovery: DiscoveryContract
    message: str = "The requested ticker could not be confirmed from this run's sources and budgets. Check the ticker; this does not prove it is invalid. Downstream research, scoring and reporting were skipped."
