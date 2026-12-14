"""Structured output models for stock scoring and ranking."""

from datetime import date

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictFloat,
    field_validator,
    model_validator,
)

from .common import ResearchParameter, StrictContract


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


class QualitativeJudgment(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_judgments(cls, value):
        from projects.stock_picker.services.research_validation import (
            prepare_qualitative_payload,
        )

        return prepare_qualitative_payload(value)

    ticker: str
    competitive_advantage: ResearchParameter[StrictFloat]
    risk_profile: ResearchParameter[StrictFloat]

    @field_validator("competitive_advantage", "risk_profile", mode="before")
    @classmethod
    def discard_unknown_numeric_score(cls, value, info):
        """Discard an explicitly unknown judgment before the shared contract runs.

        Bedrock validates its response model before our approval guardrail. A
        field-level copy fixes only this qualitative format inconsistency; the
        global research contract, extra-field and evidence checks stay intact.
        """
        if (
            isinstance(value, dict)
            and set(value) == {"status", "value", "evidence_ids", "reason"}
            and value.get("status") in {"UNAVAILABLE", "UNVERIFIED"}
            and isinstance(value.get("value"), (int, float))
            and not isinstance(value["value"], bool)
        ):
            from projects.stock_picker.runtime_context import emit_activity

            cleaned = {**value, "value": None}
            emit_activity(
                "qualitative_normalization",
                ticker=info.data.get("ticker", "unidentified company"),
                category=info.field_name,
                status=value["status"],
                discarded=value["value"],
            )
            return cleaned
        return value

    @model_validator(mode="after")
    def ranges(self):
        for item in (self.competitive_advantage, self.risk_profile):
            if not item.reason:
                raise ValueError(
                    "Qualitative judgments require an explanation in reason."
                )
            if item.status == "AVAILABLE" and not 0 <= item.value <= 100:
                raise ValueError("Qualitative scores must be between 0 and 100.")
        return self


class RankingAnalysis(StrictContract):
    companies: list[QualitativeJudgment]
    analysis: str = Field(min_length=1)


class CoveredCompany(StrictContract):
    company_name: str
    ticker: str
    scores: dict[str, float | None]
    weighted_score: float | None
    rank: int | None
    ranking_group: str | None
    coverage: float
    missing_categories: list[str]
    assessment_status: str
    limitations: list[str]
    reasons: list[str]
    score_explanations: dict[str, str]


class ContractScoringResult(StrictContract):
    companies: list[CoveredCompany]
    company_assessments: list[CoveredCompany]
    excluded_companies: dict[str, list[str]]
    methodology: str
    minimum_coverage: float
    analysis: str
    qualitative_assessments: list[QualitativeJudgment]
