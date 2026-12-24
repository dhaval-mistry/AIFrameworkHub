"""Planner: turns the question into web searches. It never answers the question."""

from pydantic import BaseModel, Field

from projects.query_quest.agents.bedrock_agent import BedrockAgent
from projects.query_quest.config import positive_int

PROMPT = """
You are the Planner Agent for QueryQuest.

Your ONLY responsibility is to create a research plan.

Given a user question:
1. Understand the research objective.
2. Generate exactly {search_count} web search queries.
3. Make each query specific, relevant, and no more than 200 characters.
4. Provide a short purpose for each search.

IMPORTANT:
- Do not answer the research question.
- Do not generate an article.
- Do not compare or recommend products.
- Do not invent research findings.
- Return only the structured search plan.
"""


class WebSearchItem(BaseModel):
    reason: str = Field(
        description="Your reasoning for why this search is important to the query."
    )
    query: str = Field(
        min_length=1,
        max_length=200,
        description="The search term to use for the web search.",
    )


class WebSearchPlan(BaseModel):
    searches: list[WebSearchItem] = Field(
        description="A list of web searches to perform to best answer the query."
    )


def create_planner() -> BedrockAgent[WebSearchPlan]:
    count = positive_int("QUERY_QUEST_PLANNED_SEARCHES", 5)
    return BedrockAgent("Planner", PROMPT.format(search_count=count), WebSearchPlan)
