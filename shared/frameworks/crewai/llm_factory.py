"""Create CrewAI LLM instances using environment-based configuration."""

import os

from crewai import LLM
from crewai.llms.base_llm import BaseLLM

from shared.frameworks.crewai.bedrock_compat import CompatibleBedrockLLM


def create_llm(
    env_variable: str, *, requires_execution_budget: bool = False
) -> BaseLLM:
    """Create an LLM using environment-based model configuration."""

    model = os.getenv(env_variable)

    if not model or not model.strip():
        raise ValueError(f"Missing required environment variable: {env_variable}")

    model = model.strip()

    # Use the compatibility adapter only for DeepSeek V3.2
    # running through AWS Bedrock.
    if model == "bedrock/deepseek.v3.2":
        return CompatibleBedrockLLM(
            model=model.removeprefix("bedrock/"),
            requires_execution_budget=requires_execution_budget,
        )

    # Preserve native CrewAI initialization for other models.
    return LLM(model=model)
