
"""CrewAI adapter for the shared AWS Web Search service."""

import json
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from shared.providers.aws.web_search import search_web


class WebSearchInput(BaseModel):
    """Define the input arguments available to the AI agent."""

    query: str = Field(
        ...,
        description="A specific web search query."
    )

    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of search results to retrieve."
    )


class AWSWebSearchTool(BaseTool):
    """Allow CrewAI agents to search the web using AWS AgentCore."""

    name: str = "AWS Web Search"

    description: str = (
        "Search the web for current information, financial reports, "
        "company news, market trends and other relevant evidence. "
        "Returns source titles, URLs, extracted content and "
        "publication dates when available."
    )

    args_schema: Type[BaseModel] = WebSearchInput

    def _run(self, query: str, max_results: int = 5) -> str:
        """Execute the search and return structured results to the agent."""

        results = search_web(
            query=query,
            max_results=max_results
        )

        return json.dumps(
            results,
            ensure_ascii=False
        )
