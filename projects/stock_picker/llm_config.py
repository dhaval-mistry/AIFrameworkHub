"""Configure CrewAI language models for the Stock Picker project."""

from shared.frameworks.crewai.llm_factory import create_llm

# Default LLM for all specialist agents.
specialist_llm = create_llm("STOCK_PICKER_MODEL")

# Separate manager configuration allows us to select a more
# capable model later without changing specialist agents.
manager_llm = create_llm("STOCK_PICKER_MANAGER_MODEL")