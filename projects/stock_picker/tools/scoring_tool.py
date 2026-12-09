
"""CrewAI adapter for the Stock Picker scoring service."""

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from projects.stock_picker.models.ranking import (
    ScoreBreakdown,
    RankedCompany,
)

from projects.stock_picker.services.scoring import rank_companies


class CompanyScoringInput(BaseModel):
    """Evidence-based company assessment provided by the agent."""

    company_name: str
    ticker: str

    scores: ScoreBreakdown

    ranking_reason: str

    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ScoringToolInput(BaseModel):
    """Input contract for the stock scoring tool."""

    companies: list[CompanyScoringInput] = Field(
        min_length=1,
        description="Companies with evidence-based category scores.",
    )


class StockScoringTool(BaseTool):
    """Calculate weighted scores and rank companies using Python."""

    name: str = "Stock Scoring Tool"

    description: str = (
        "Calculate weighted company scores and determine rankings "
        "using predefined business rules. Provide category scores "
        "between 0 and 100 based on research evidence. "
        "Higher risk profile scores represent lower risk. "
        "Do not invent scores when evidence is insufficient."
    )

    args_schema: Type[BaseModel] = ScoringToolInput

    def _run(
        self,
        companies: list[CompanyScoringInput],
    ) -> str:
        """Validate input and delegate calculations to Python."""

        candidates = []

        for company in companies:
            # Tool arguments may arrive as dictionaries.
            validated = CompanyScoringInput.model_validate(company)

            candidates.append(
                RankedCompany(
                    **validated.model_dump(),
                    rank=1,
                    weighted_score=0,
                )
            )

        ranked = rank_companies(candidates)

        # Serialize the calculated results for the agent.
        return ScoringToolResult(
            companies=ranked
        ).model_dump_json()


class ScoringToolResult(BaseModel):
    """Deterministic scoring results returned to the agent."""

    companies: list[RankedCompany]
