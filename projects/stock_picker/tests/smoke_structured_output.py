
"""Validate CrewAI structured research output using Pydantic."""

from datetime import date

from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai import Agent, Task, Crew, Process
from crewai.project.json_loader import load_json_crew_project

from projects.stock_picker.models.company import CompanyDiscoveryResult


# Load the existing Stock Picker configuration.
project = load_json_crew_project(
    REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"
)

# Reuse the actual Company Finder agent.
agent_config = dict(
    project.agents["trending_company_finder"].kwargs
)

agent_config["verbose"] = True
agent_config["max_iter"] = 5

agent = Agent(**agent_config)

# Test structured output with a small research scope
# to minimize token consumption.
task = Task(
    description=(
        "The current research date is {current_date}. "
        "Identify two relevant US-listed companies in the "
        "{industry} industry using AWS Web Search. "
        "Prioritize recent developments and reliable sources. "
        "Do not invent information. "
        "Disclose any research limitations."
    ),
    expected_output=(
        "A structured company discovery result containing "
        "company details, recent developments, supporting "
        "sources and research limitations."
    ),
    agent=agent,
    output_pydantic=CompanyDiscoveryResult,
)

crew = Crew(
    agents=[agent],
    tasks=[task],
    process=Process.sequential,
    verbose=True,
    memory=False,
    planning=False,
)

result = crew.kickoff(
    inputs={
        "industry": "Semiconductors",
        "current_date": date.today().isoformat(),
    }
)

# Inspect the structured result instead of raw text.
structured_output = result.tasks_output[0].pydantic

if structured_output is None:
    raise RuntimeError(
        "CrewAI did not produce a Pydantic output."
    )

print("\n--- Structured Output ---")
print(structured_output.model_dump_json(indent=2))

print("\n--- Python Object Validation ---")
print("Type:", type(structured_output).__name__)
print("Companies:", len(structured_output.companies))

for company in structured_output.companies:
    print(
        company.ticker,
        company.company_name,
        "Sources:", len(company.sources)
    )

print("\n--- Token Usage ---")
print(crew.usage_metrics)
