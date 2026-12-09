
"""Structured output models for market intelligence research."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .common import ResearchSource


class MarketDevelopment(BaseModel):
    """Represent a business or market event affecting a company."""

    title: str
    event_date: date | None = None

    category: Literal[
        "product",
        "partnership",
        "competition",
        "regulation",
        "earnings",
        "industry",
        "other",
    ]

    summary: str

    impact: Literal[
        "positive",
        "negative",
        "neutral",
        "mixed",
        "unknown",
    ]

    impact_reason: str

    sources: list[ResearchSource] = Field(
        min_length=1
    )


class CompanyMarketAnalysis(BaseModel):
    """Market intelligence collected for an individual company."""

    company_name: str
    ticker: str

    market_sentiment: Literal[
        "positive",
        "negative",
        "neutral",
        "mixed",
        "unknown",
    ]

    competitive_position: str

    competitors: list[str] = Field(
        default_factory=list
    )

    growth_opportunities: list[str] = Field(
        default_factory=list
    )

    competitive_advantages: list[str] = Field(
        default_factory=list
    )

    developments: list[MarketDevelopment] = Field(
        default_factory=list
    )

    sources: list[ResearchSource] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )


class MarketAnalysisResult(BaseModel):
    """Market intelligence output for all selected companies."""

    research_date: date
    industry: str
    news_days: int = Field(gt=0)

    industry_outlook: str

    companies: list[CompanyMarketAnalysis]

    limitations: list[str] = Field(
        default_factory=list
    )
