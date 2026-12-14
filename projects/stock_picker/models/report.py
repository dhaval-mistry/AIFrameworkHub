"""Structured output models for the final research report."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .common import ResearchSource, StrictContract
from .company import DiscoveryContract
from .ranking import ContractScoringResult, RankedCompany
from .stock_picker_input import StockPickerInput


class InvestmentResearchReport(BaseModel):
    """Final research report presented to the user."""

    research_date: date
    industry: str

    risk_tolerance: str
    investment_horizon: str

    executive_summary: str

    industry_outlook: str

    shortlisted_companies: list[RankedCompany] = Field(max_length=3)

    key_findings: list[str] = Field(default_factory=list)

    key_risks: list[str] = Field(default_factory=list)

    research_limitations: list[str] = Field(default_factory=list)

    sources: list[ResearchSource] = Field(default_factory=list)

    # Keep exclusions even when there are no eligible shortlist candidates.
    excluded_companies: dict[str, list[str]] = Field(default_factory=dict)

    conclusion: str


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
    industry: str
    requested_company_count: int
    approved_company_count: Literal[0] = 0
    discovery: DiscoveryContract
    message: str = "No evidence-supported companies were approved within this run's sources and budgets. This does not mean no such companies exist. Downstream research, scoring and reporting were skipped."
