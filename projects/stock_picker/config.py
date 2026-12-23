"""Operational settings overlay the JSONC-defined research architecture."""

import os
from pathlib import Path
from typing import Self

from crewai import Crew
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StockPickerSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    discovery_max_iter: int = Field(default=5, ge=1, le=100)
    financial_max_iter: int = Field(default=7, ge=1, le=100)
    market_max_iter: int = Field(default=6, ge=1, le=100)
    risk_max_iter: int = Field(default=3, ge=1, le=100)
    analyst_max_iter: int = Field(default=3, ge=1, le=100)
    max_llm_calls: int = Field(default=24, ge=1)
    guardrail_max_retries: int = Field(default=2, ge=0, le=10)
    risk_guardrail_max_retries: int = Field(default=1, ge=0, le=10)
    ranking_guardrail_max_retries: int = Field(default=1, ge=0, le=10)
    minimum_scoring_coverage: float = Field(
        default=60, ge=0, le=100, allow_inf_nan=False
    )
    company_count: int = Field(default=1, ge=1, le=10)
    news_days: int = Field(default=90, gt=0)
    # Discovery may need a fallback lookup to prove each company's exchange;
    # 2 left none spare (2026-12-22 Banking run), so the owner raised it to 5.
    discovery_max_searches: int = Field(default=5, ge=0)
    financial_max_searches: int = Field(default=3, ge=0)
    market_max_searches: int = Field(default=2, ge=0)
    risk_max_searches: int = Field(default=2, ge=0)
    discovery_domains: str = "nasdaq.com,nyse.com,sec.gov"
    financial_domains: str = "sec.gov,finance.yahoo.com"
    market_domains: str = "reuters.com,bloomberg.com,cnbc.com"
    risk_domains: str = "sec.gov,reuters.com,ftc.gov,justice.gov"
    # Empty preferences retain the previous combined allowlist for old setups.
    discovery_preferred_domains: str = ""
    financial_preferred_domains: str = ""
    market_preferred_domains: str = ""
    risk_preferred_domains: str = ""
    market_background_max_age_days: int = Field(default=365, ge=1)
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
        "discovery_preferred_domains",
        "financial_preferred_domains",
        "market_preferred_domains",
        "risk_preferred_domains",
    )
    @classmethod
    def validate_domains(cls, value, info):
        from projects.stock_picker.research_search import domains

        if (
            not domains(value)
            and info.field_name != "official_domains"
            and not info.field_name.endswith("_preferred_domains")
        ):
            raise ValueError("Stage domain lists cannot be empty.")
        return value

    @model_validator(mode="after")
    def validate_source_unions(self):
        from projects.stock_picker.research_search import domains

        for stage in ("discovery", "financial", "market", "risk"):
            domains(
                getattr(self, stage + "_domains")
                + ","
                + getattr(self, stage + "_preferred_domains")
                + ","
                + self.official_domains
            )
        return self

    @field_validator("verbose", "save_outputs", mode="before")
    @classmethod
    def parse_verbose(cls, value):
        if value is True or value is False:
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise ValueError("Boolean settings must be true or false.")

    @field_validator("max_llm_calls", mode="before")
    @classmethod
    def parse_call_limit(cls, value):
        if type(value) is int or (
            isinstance(value, str) and value.isascii() and value.isdecimal()
        ):
            return value
        raise ValueError("LLM-call allowance must be a positive whole number.")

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
    """Apply public per-agent controls; native tasks retain their own tools.

    Task IDs identify specialists without depending on editable role wording
    or on the order of agents in the JSONC file.
    """
    from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM

    # Fail before authentication rather than advertise a ceiling on a provider
    # whose inference handlers do not participate in this execution allowance.
    # CrewAI 1.15.50 stores these deprecated fields on the instance. Read
    # their configured values without invoking the warning-emitting descriptors.
    models = [vars(crew).get("function_calling_llm")]
    for agent in crew.agents:
        models.extend([agent.llm, vars(agent).get("function_calling_llm")])
    if any(
        model is not None and not isinstance(model, CompatibleBedrockLLM)
        for model in models
    ):
        raise ValueError(
            "Stock Picker LLM-call budget requires CompatibleBedrockLLM for every active model."
        )
    for model in models:
        if model is not None:
            model.requires_execution_budget = True
    limits = {
        "find_trending_companies": settings.discovery_max_iter,
        "research_financials": settings.financial_max_iter,
        "analyze_market": settings.market_max_iter,
        "evaluate_risks": settings.risk_max_iter,
        "rank_companies": settings.analyst_max_iter,
        "generate_final_report": settings.analyst_max_iter,
    }
    crew.verbose = settings.verbose
    for agent in crew.agents:
        agent.verbose = settings.verbose
        agent.allow_delegation = False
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
                if tool.research_stage:
                    stage = tool.research_stage
                    tool.description += (
                        f" Stage {stage}. Preferred domains: "
                        f"{getattr(settings, stage + '_preferred_domains') or 'legacy combined allowlist'}. "
                        f"Fallback domains: {getattr(settings, stage + '_domains')}. "
                        f"Owner-approved official domains: {settings.official_domains or 'none'}. "
                        f"Market background freshness: {settings.market_background_max_age_days} days. "
                        "Each lookup sends at most one request; fallback consumes the same stage budget."
                    )
        if task.name in {"rank_companies", "generate_final_report"}:
            task.agent.tools = []
            task.tools = []
        task.agent.max_iter = limits[task.name]
        task.guardrail_max_retries = settings.guardrail_max_retries
        if task.name == "evaluate_risks":
            task.guardrail_max_retries = settings.risk_guardrail_max_retries
        elif task.name == "rank_companies":
            task.guardrail_max_retries = settings.ranking_guardrail_max_retries
