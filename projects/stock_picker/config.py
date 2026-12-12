"""Operational settings overlay the JSONC-defined research architecture."""

import os
from pathlib import Path
from typing import Self

from crewai import Crew
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StockPickerSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    manager_max_iter: int = Field(default=8, ge=1, le=100)
    discovery_max_iter: int = Field(default=5, ge=1, le=100)
    financial_max_iter: int = Field(default=7, ge=1, le=100)
    market_max_iter: int = Field(default=6, ge=1, le=100)
    risk_max_iter: int = Field(default=3, ge=1, le=100)
    analyst_max_iter: int = Field(default=3, ge=1, le=100)
    guardrail_max_retries: int = Field(default=2, ge=0, le=10)
    risk_guardrail_max_retries: int = Field(default=1, ge=0, le=10)
    ranking_guardrail_max_retries: int = Field(default=1, ge=0, le=10)
    company_count: int = Field(default=1, ge=1, le=10)
    news_days: int = Field(default=30, gt=0)
    discovery_max_searches: int = Field(default=2, ge=0)
    financial_max_searches: int = Field(default=3, ge=0)
    market_max_searches: int = Field(default=2, ge=0)
    risk_max_searches: int = Field(default=2, ge=0)
    discovery_domains: str = "nasdaq.com,nyse.com,sec.gov"
    financial_domains: str = "sec.gov,finance.yahoo.com"
    market_domains: str = "reuters.com,bloomberg.com,cnbc.com"
    risk_domains: str = "sec.gov,reuters.com,ftc.gov,justice.gov"
    official_domains: str = ""
    verbose: bool = True
    save_outputs: bool = True
    output_dir: Path = Path("outputs/stock_picker")

    @field_validator(
        "discovery_domains",
        "financial_domains",
        "market_domains",
        "risk_domains",
        "official_domains",
    )
    @classmethod
    def validate_domains(cls, value, info):
        from projects.stock_picker.research_search import domains

        if not domains(value) and info.field_name != "official_domains":
            raise ValueError("Stage domain lists cannot be empty.")
        return value

    @field_validator("verbose", "save_outputs", mode="before")
    @classmethod
    def parse_verbose(cls, value):
        if value is True or value is False:
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise ValueError("Boolean settings must be true or false.")

    @field_validator("output_dir", mode="before")
    @classmethod
    def check_output_dir(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("Output directory cannot be empty.")
        return value

    @classmethod
    def from_environment(cls) -> Self:
        return cls.model_validate(
            {
                name: os.environ[f"STOCK_PICKER_{name.upper()}"]
                for name in cls.model_fields
                if f"STOCK_PICKER_{name.upper()}" in os.environ
            }
        )


def configure_crew(crew: Crew, settings: StockPickerSettings) -> None:
    """Apply public controls and keep specialist tools out of manager tasks.

    Task IDs identify specialists without depending on editable role wording
    or on the order of agents in the JSONC file.
    """
    limits = {
        "find_trending_companies": settings.discovery_max_iter,
        "research_financials": settings.financial_max_iter,
        "analyze_market": settings.market_max_iter,
        "evaluate_risks": settings.risk_max_iter,
        "rank_companies": settings.analyst_max_iter,
        "generate_final_report": settings.analyst_max_iter,
    }
    crew.verbose = settings.verbose
    crew.manager_agent.max_iter = settings.manager_max_iter
    crew.manager_agent.verbose = settings.verbose
    for agent in crew.agents:
        agent.verbose = settings.verbose
    for task in crew.tasks:
        stages = {
            "find_trending_companies": "discovery",
            "research_financials": "financial",
            "analyze_market": "market",
            "evaluate_risks": "risk",
        }
        for tool in task.agent.tools:
            if tool.name == "AWS Web Search":
                tool.research_stage = stages.get(task.name)
        task.agent.max_iter = limits[task.name]
        task.guardrail_max_retries = settings.guardrail_max_retries
        if task.name == "evaluate_risks":
            task.guardrail_max_retries = settings.risk_guardrail_max_retries
        elif task.name == "rank_companies":
            task.guardrail_max_retries = settings.ranking_guardrail_max_retries
        if crew.process.value == "hierarchical":
            # CrewAI 1.15.50 aliases Task.tools to specialist Agent.tools at
            # construction, then offers those tools to the manager. Assign a
            # NEW list (do not clear the shared list): native delegation still
            # builds worker tasks with each specialist's unchanged own tools.
            task.tools = []
