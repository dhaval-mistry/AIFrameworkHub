
"""Structured output models for independent risk research."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .common import ResearchSource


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

    mitigating_factors: list[str] = Field(
        default_factory=list
    )

    sources: list[ResearchSource] = Field(
        min_length=1
    )


class CompanyRiskAnalysis(BaseModel):
    """Independent risk assessment for an individual company."""

    company_name: str
    ticker: str

    overall_risk: RiskLevel
    assessment_reason: str

    risks: list[RiskFinding] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )


class RiskAnalysisResult(BaseModel):
    """Risk research output for all selected companies."""

    research_date: date
    industry: str

    industry_risks: list[RiskFinding] = Field(
        default_factory=list
    )

    companies: list[CompanyRiskAnalysis]

    limitations: list[str] = Field(
        default_factory=list
    )
