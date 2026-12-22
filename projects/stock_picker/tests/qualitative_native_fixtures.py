"""Offline transport fixtures: real installed Bedrock parser, no AWS client."""

from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

from crewai.events.event_bus import crewai_event_bus
from crewai.llms.providers.bedrock.completion import BedrockCompletion
from pydantic import Field, StrictFloat

from projects.stock_picker.models.common import ResearchParameter, StrictContract
from projects.stock_picker.models.ranking import RankingAnalysis
from shared.execution_budget import execution_budget_scope, get_execution_budget
from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM


class OriginalQualitativeJudgment(StrictContract):
    """Control with the unchanged global contract used by the failed live field."""

    ticker: str
    competitive_advantage: ResearchParameter[StrictFloat]
    risk_profile: ResearchParameter[StrictFloat]


class OriginalRankingAnalysis(StrictContract):
    companies: list[OriginalQualitativeJudgment]
    analysis: str = Field(min_length=1)


def aws_response(payload):
    return {
        "ResponseMetadata": {"HTTPStatusCode": 200, "RequestId": "OFFLINE-FIXTURE"},
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": "offline-fixture",
                            "name": "structured_output",
                            "input": deepcopy(payload),
                        }
                    }
                ],
            }
        },
        "stopReason": "tool_use",
        "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
    }


def native_response(payload, model=RankingAnalysis, context="OFFLINE fixture only"):
    """Only replace AWS transport. call/_handle_converse/model_validate are real."""
    response = aws_response(payload)
    client = SimpleNamespace(converse=Mock(return_value=response))
    with (
        execution_budget_scope(1000)
        if get_execution_budget() is None
        else nullcontext(),
        patch.object(BedrockCompletion, "_build_sync_client", return_value=client),
    ):
        llm = CompatibleBedrockLLM(model="deepseek.v3.2", region_name="us-east-2")
        try:
            result = llm.call(
                [{"role": "user", "content": context}], response_model=model
            )
        finally:
            crewai_event_bus.flush()
            client.converse.assert_called_once()
    request = client.converse.call_args.kwargs
    assert [t["toolSpec"]["name"] for t in request["toolConfig"]["tools"]] == [
        "structured_output"
    ]
    # The copied normalization must not rewrite the original provider response.
    assert response["output"]["message"]["content"][0]["toolUse"]["input"] == payload
    return result, request
