"""Structured output models for market intelligence research."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .common import ResearchParameter, ResearchSource, StrictContract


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

    sources: list[ResearchSource] = Field(min_length=1)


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

    competitors: list[str] = Field(default_factory=list)

    growth_opportunities: list[str] = Field(default_factory=list)

    competitive_advantages: list[str] = Field(default_factory=list)

    developments: list[MarketDevelopment] = Field(default_factory=list)

    sources: list[ResearchSource] = Field(default_factory=list)

    limitations: list[str] = Field(default_factory=list)


class MarketAnalysisResult(BaseModel):
    """Market intelligence output for all selected companies."""

    research_date: date
    industry: str
    news_days: int = Field(gt=0)

    industry_outlook: str

    companies: list[CompanyMarketAnalysis]

    limitations: list[str] = Field(default_factory=list)


class DevelopmentContract(StrictContract):
    title: str = Field(min_length=1)
    event_date: date | None
    summary: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    date_reason: str | None


class MarketCompanyContract(StrictContract):
    ticker: str
    M01: ResearchParameter[str]
    M02: ResearchParameter[list[DevelopmentContract]]
    M03: ResearchParameter[str]
    M04: ResearchParameter[list[str]]
    M05: ResearchParameter[list[str]]
    M06: ResearchParameter[list[str]]
    M07: ResearchParameter[
        Literal["positive", "negative", "neutral", "mixed", "unknown"]
    ]


class MarketContract(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_parameters(cls, value):
        # Bedrock invokes this before strict leaf validation, not only in guards.
        from projects.stock_picker.services.research_validation import (
            prepare_research_payload,
        )

        return prepare_research_payload(value, cls, "market")

    research_date: date
    industry: str
    news_days: int = Field(gt=0)
    companies: list[MarketCompanyContract]
