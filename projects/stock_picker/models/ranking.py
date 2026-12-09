
"""Structured output models for stock scoring and ranking."""

from datetime import date

from pydantic import BaseModel, Field


class ScoreBreakdown(BaseModel):
    """Individual evaluation scores on a scale of 0 to 100."""

    financial_strength: float = Field(ge=0, le=100)
    growth_potential: float = Field(ge=0, le=100)
    valuation: float = Field(ge=0, le=100)
    competitive_advantage: float = Field(ge=0, le=100)
    risk_profile: float = Field(ge=0, le=100)


class RankedCompany(BaseModel):
    """Represent a company evaluated by the scoring tool."""

    company_name: str
    ticker: str

    rank: int = Field(ge=1)

    scores: ScoreBreakdown

    weighted_score: float = Field(ge=0, le=100)

    ranking_reason: str

    strengths: list[str] = Field(default_factory=list)

    concerns: list[str] = Field(default_factory=list)

    limitations: list[str] = Field(default_factory=list)


class StockRankingResult(BaseModel):
    """Ranking results for the evaluated companies."""

    research_date: date
    industry: str
    risk_tolerance: str
    investment_horizon: str

    companies: list[RankedCompany]

    methodology: str

    excluded_companies: list[str] = Field(default_factory=list)

    limitations: list[str] = Field(default_factory=list)
