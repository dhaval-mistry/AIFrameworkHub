"""Structured output models for company discovery."""

from datetime import date

from pydantic import BaseModel, Field, model_validator

from .common import ResearchParameter, ResearchSource, StrictContract


class CompanyCandidate(BaseModel):
    """Represent a publicly traded company selected for research."""

    company_name: str = Field(description="Official company name.")

    ticker: str = Field(description="Stock market ticker symbol.")

    exchange: str = Field(description="Stock exchange where the company is listed.")

    industry: str = Field(description="Primary industry of the company.")

    business_summary: str = Field(
        description="Brief explanation of the company's business."
    )

    discovery_reason: str = Field(
        description="Why this company is relevant to the research."
    )

    recent_developments: list[str] = Field(
        description="Recent developments supporting company selection."
    )

    sources: list[ResearchSource] = Field(
        min_length=1, description="Evidence supporting the company selection."
    )


class CompanyDiscoveryResult(BaseModel):
    """Structured output produced by the Company Finder agent."""

    research_date: date = Field(description="Date on which the research was conducted.")

    industry: str = Field(description="Industry requested by the user.")

    industry_summary: str = Field(description="Summary of current industry trends.")

    companies: list[CompanyCandidate] = Field(
        description="Publicly traded companies selected for further research."
    )

    limitations: list[str] = Field(
        default_factory=list, description="Missing information or research limitations."
    )


class DiscoveryCompany(StrictContract):
    D01: ResearchParameter[str]
    D02: ResearchParameter[str]
    D03: ResearchParameter[str]
    D04: ResearchParameter[str]
    D05: ResearchParameter[str]
    D06: ResearchParameter[str]

    @property
    def ticker(self):
        return self.D02.value or ""

    @property
    def company_name(self):
        return self.D01.value or ""


class DiscoveryContract(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_parameters(cls, value):
        # Bedrock invokes this before strict leaf validation, not only in guards.
        from projects.stock_picker.services.research_validation import (
            prepare_research_payload,
        )

        return prepare_research_payload(value, cls, "discovery")

    research_date: date
    industry: str
    companies: list[DiscoveryCompany]
