"""Structured output models for company discovery."""

from datetime import date

from pydantic import model_validator

from .common import ResearchParameter, StrictContract


class DiscoveryCompany(StrictContract):
    D01: ResearchParameter[str]
    D02: ResearchParameter[str]
    D03: ResearchParameter[str]
    D04: ResearchParameter[str]
    D05: ResearchParameter[str]
    D06: ResearchParameter[str]

    @property
    def ticker(self):
        return self.D02.value or ""

    @property
    def company_name(self):
        return self.D01.value or ""


class DiscoveryContract(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_parameters(cls, value):
        # Bedrock invokes this before strict leaf validation, not only in guards.
        from projects.stock_picker.services.research_validation import (
            prepare_research_payload,
        )

        return prepare_research_payload(value, cls, "discovery")

    research_date: date
    industry: str
    companies: list[DiscoveryCompany]
