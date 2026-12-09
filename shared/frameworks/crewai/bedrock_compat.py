"""Model-specific compatibility extensions for CrewAI on AWS Bedrock."""

from crewai.llms.providers.bedrock.completion import BedrockCompletion


class CompatibleBedrockLLM(BedrockCompletion):
    """Extend native CrewAI Bedrock support for model-specific limitations."""

    def supports_stop_words(self) -> bool:
        """Disable stop sequences for models that reject them."""

        if self.model.lower() == "deepseek.v3.2":
            return False

        # Preserve CrewAI's existing behavior for all other models.
        return super().supports_stop_words()