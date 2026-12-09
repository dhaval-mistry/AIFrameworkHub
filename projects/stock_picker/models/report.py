"""Structured output models for the final research report."""

from datetime import date

from pydantic import BaseModel, Field

from .common import ResearchSource
from .ranking import RankedCompany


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
