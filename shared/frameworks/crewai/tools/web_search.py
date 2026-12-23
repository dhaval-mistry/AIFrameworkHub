"""CrewAI adapter for the shared AWS Web Search service."""

import json
from typing import Literal, Self

from crewai.tools import BaseTool
from crewai.types.callback import SerializableCallable
from pydantic import BaseModel, Field, create_model, field_validator, model_validator

from shared.providers.aws.web_search import search_web
from shared.settings import WebSearchSettings


def never_cache_search(_arguments=None, _result=None):
    # The execution-local policy cache owns reuse. Native caching must not
    # retain provider errors or bypass source/date policy in another run.
    return False


class WebSearchInput(BaseModel):
    """Define the input arguments available to the AI agent."""

    query: str | None = Field(
        default=None,
        description="General searches only. Research stages must omit this field.",
    )
    company_tickers: list[str] | None = Field(
        default=None,
        min_length=1,
        description='Research stages: a JSON array of tickers, e.g. ["TICKER"]. Discovery: exactly one requested ticker; Financial/Market/Risk: approved Discovery tickers.',
    )
    intent: (
        Literal[
            "company_profile",
            "exchange_listing",
            "financial_results",
            "cash_debt_cash_flow",
            "valuation",
            "recent_news",
            "competitive_background",
            "filing_risks",
            "material_risk_news",
        ]
        | None
    ) = None
    source_group: Literal["preferred", "fallback"] = "preferred"
    purpose: Literal["recent", "background"] = Field(
        default="recent",
        description="background is only for Market competitive positioning, competitors and advantages.",
    )

    max_results: int = Field(
        default_factory=lambda: WebSearchSettings.from_environment().default_results,
        ge=1,
        le=25,
        description="Maximum number of search results to retrieve.",
    )

    @field_validator("company_tickers", mode="before")
    @classmethod
    def decode_company_tickers(cls, value):
        # Bedrock occasionally returns an array encoded as a JSON string.
        # Keep the tool schema an array and still validate scope before searching.
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (ValueError, RecursionError) as exc:
                raise ValueError("company_tickers must be a valid JSON array.") from exc
            if not isinstance(value, list):
                raise ValueError("company_tickers must be a JSON array.")  # noqa: TRY004 - Pydantic reports ValueError as a validation error
        if value is not None and (
            not isinstance(value, list) or any(not isinstance(t, str) for t in value)
        ):
            raise ValueError("company_tickers must be an array of ticker strings.")
        return value


class AWSWebSearchTool(BaseTool):
    """Allow CrewAI agents to search the web using AWS AgentCore."""

    research_stage: str | None = Field(default=None, exclude=True)
    cache_function: SerializableCallable = never_cache_search
    name: str = "AWS Web Search"

    description: str = (
        "Search the web for current information, financial reports, "
        "company news, market trends and other relevant evidence. "
        "Returns source titles, URLs, extracted content and "
        "publication dates in the configured research timezone and original "
        "publishedAt timestamps when available. Text is capped per result; "
        "text_truncated=true means a targeted follow-up query may be needed. "
        "Start with the configured result default; request more only when necessary."
        " Research-stage results contain search_status and results. Empty, filtered, provider_error "
        "and budget_exhausted are distinct; none permits invented facts. Use fallback explicitly "
        "only for evidence gaps; it is not a free extra request. Reuse returned evidence IDs."
        " Research stages must omit query and supply company_tickers plus an intent; Python constructs the query."
    )

    args_schema: type[BaseModel] = WebSearchInput

    @model_validator(mode="after")
    def configure_input_schema(self) -> Self:
        # The model sees the effective default AND maximum, not stale constants.
        settings = WebSearchSettings.from_environment()
        self.args_schema = create_model(
            "ConfiguredWebSearchInput",
            __base__=WebSearchInput,
            max_results=(
                int,
                Field(default=settings.default_results, ge=1, le=settings.max_results),
            ),
        )
        return self

    def _run(
        self,
        query: str | None = None,
        max_results: int | None = None,
        source_group: str = "preferred",
        purpose: str = "recent",
        company_tickers: list[str] | None = None,
        intent: str | None = None,
    ) -> str:
        """Execute the search and return structured results to the agent."""

        if self.research_stage is not None:
            from projects.stock_picker.research_search import research_search

            try:
                results = research_search(
                    self.research_stage,
                    query,
                    max_results,
                    source_group,
                    purpose,
                    company_tickers,
                    intent,
                )
            except RuntimeError as exc:
                return str(exc)
        else:
            # An unconfigured native loader must fail closed inside research,
            # rather than silently bypassing the application stage policy.
            from projects.stock_picker.runtime_context import get_research_context

            try:
                get_research_context()
            except RuntimeError:
                pass
            else:
                return "Web search requires a configured research stage; use the application launcher."
            results = search_web(query=query, max_results=max_results)

        return json.dumps(results, ensure_ascii=False)
