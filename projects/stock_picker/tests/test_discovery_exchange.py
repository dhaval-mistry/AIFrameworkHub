"""Offline replay of the Discovery exchange gap using short captured excerpts."""

import json

from contract_fixtures import parameter
from crewai.tasks.task_output import TaskOutput
from test_research_search import INPUTS

from projects.stock_picker.guardrails.company_discovery import (
    company_discovery_guardrail,
)
from projects.stock_picker.runtime_context import (
    initialize_research_context,
    record_collected_evidence,
    research_execution_scope,
)


def test_discovery_requires_exchange_evidence_and_accepts_empty_retry():
    inputs = {**INPUTS, "industry": "Semiconductors", "company_count": 1}
    with research_execution_scope():
        initialize_research_context(inputs)
        quote, article = record_collected_evidence(
            [
                {
                    "url": "https://finance.yahoo.com/__companyInsights/NVDA/",
                    "title": "NVIDIA Corporation (NVDA)",
                    "text": "NasdaqGS - Delayed Quote • USD\nNVIDIA Corporation (NVDA)",
                },
                {
                    "url": "https://finance.yahoo.com/news/chip-stocks-split-nasdaq.html",
                    "title": "AMAT and TSMC Gain While NVDA and Intel Retreat",
                    "text": "NVIDIA (Nasdaq: NVDA)",
                },
            ],
            "discovery",
        )
        q, a = quote["evidence_id"], article["evidence_id"]
        company = {
            "D01": parameter("NVIDIA Corporation", [q]),
            "D02": parameter("NVDA", [q]),
            "D03": {
                "status": "UNVERIFIED",
                "value": None,
                "evidence_ids": [],
                "reason": "The agent did not verify the exchange.",
            },
            "D04": parameter("Semiconductors", [q]),
            "D05": parameter(None, []),
            "D06": parameter("Semiconductor company", [a]),
        }
        envelope = {
            "research_date": inputs["current_date"],
            "industry": inputs["industry"],
            "companies": [company],
        }

        def guard(companies):
            return company_discovery_guardrail(
                TaskOutput(
                    description="Offline Discovery replay",
                    agent="Discovery",
                    raw=json.dumps({**envelope, "companies": companies}),
                )
            )

        passed, feedback = guard([company])
        assert not passed
        assert "NVDA" in feedback and "D03" in feedback and "fallback" in feedback
        assert '"companies": []' in feedback
        passed, empty = guard([])
        assert passed and empty.pydantic.companies == []

        # The quote label is not a literal match for a different exchange label.
        company["D03"] = parameter("Nasdaq", [q])
        passed, feedback = guard([company])
        assert not passed and "D03" in feedback

        # The captured article directly pairs the exchange and ticker.
        company["D03"] = parameter("Nasdaq", [a])
        passed, approved = guard([company])
        assert passed, approved
        assert approved.pydantic.companies[0].D03.evidence_ids == [a]
