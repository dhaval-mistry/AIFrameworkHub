"""Structured output models for stock scoring and ranking."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class QualitativeScore(BaseModel):
    """An agent judgment, with references to already validated research."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    score: float = Field(ge=0, le=100, allow_inf_nan=False, strict=True)
    explanation: str = Field(min_length=1)
    evidence_urls: list[HttpUrl] = Field(min_length=1)
    limitations: list[str] = Field(default_factory=list)


class CompanyQualitativeAssessment(BaseModel):
    """Only these two scores may enter the tool from the LLM."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ticker: str = Field(min_length=1)
    competitive_advantage: QualitativeScore
    risk_profile: QualitativeScore

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        return value.upper()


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

    score_explanations: dict[str, str] = Field(default_factory=dict)
    qualitative_assessment: CompanyQualitativeAssessment | None = None


class StockRankingResult(BaseModel):
    """Ranking results for the evaluated companies."""

    research_date: date
    industry: str
    risk_tolerance: str
    investment_horizon: str

    companies: list[RankedCompany]

    methodology: str

    # Match the scoring tool's structure so exclusion reasons are checkable.
    excluded_companies: dict[str, list[str]] = Field(default_factory=dict)

    limitations: list[str] = Field(default_factory=list)


class QuantitativeAssessment(BaseModel):
    """Unavailable category scores stay null, with explicit reasons."""

    financial_strength: float | None = Field(default=None, ge=0, le=100)
    growth_potential: float | None = Field(default=None, ge=0, le=100)
    valuation: float | None = Field(default=None, ge=0, le=100)
    explanations: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    exclusion_reasons: list[str] = Field(default_factory=list)


class HybridScoringResult(BaseModel):
    """Authoritative tool output, including every unranked research candidate."""

    companies: list[RankedCompany]
    excluded_companies: dict[str, list[str]] = Field(default_factory=dict)
    methodology: str
    rules: dict[str, float | int]
