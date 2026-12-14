"""Structured output models for independent risk research."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .common import ResearchParameter, ResearchSource, StrictContract

RiskLevel = Literal[
    "low",
    "moderate",
    "high",
    "critical",
    "unknown",
]


class RiskFinding(BaseModel):
    """Represent an individual evidence-supported risk."""

    title: str

    category: Literal[
        "financial",
        "competitive",
        "regulatory",
        "geopolitical",
        "operational",
        "valuation",
        "technology",
        "management",
        "other",
    ]

    description: str

    severity: RiskLevel
    likelihood: RiskLevel

    potential_impact: str

    mitigating_factors: list[str] = Field(default_factory=list)

    sources: list[ResearchSource] = Field(min_length=1)


class CompanyRiskAnalysis(BaseModel):
    """Independent risk assessment for an individual company."""

    company_name: str
    ticker: str

    overall_risk: RiskLevel
    assessment_reason: str

    risks: list[RiskFinding] = Field(default_factory=list)

    limitations: list[str] = Field(default_factory=list)


class RiskAnalysisResult(BaseModel):
    """Risk research output for all selected companies."""

    research_date: date
    industry: str

    industry_risks: list[RiskFinding] = Field(default_factory=list)

    companies: list[CompanyRiskAnalysis]

    limitations: list[str] = Field(default_factory=list)


class RiskContractFinding(StrictContract):
    description: str = Field(min_length=1)
    severity: Literal["low", "moderate", "high", "critical"]
    potential_impact: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class RiskCompanyContract(StrictContract):
    ticker: str
    R01: ResearchParameter[list[RiskContractFinding]]
    R02: ResearchParameter[list[RiskContractFinding]]
    R03: ResearchParameter[list[RiskContractFinding]]
    R04: ResearchParameter[list[RiskContractFinding]]
    R05: ResearchParameter[list[RiskContractFinding]]
    R06: ResearchParameter[list[RiskContractFinding]]
    R07: ResearchParameter[list[RiskContractFinding]]


class RiskContract(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_parameters(cls, value):
        # Bedrock invokes this before strict leaf validation, not only in guards.
        from projects.stock_picker.services.research_validation import (
            prepare_research_payload,
        )

        return prepare_research_payload(value, cls, "risk")

    research_date: date
    industry: str
    companies: list[RiskCompanyContract]
