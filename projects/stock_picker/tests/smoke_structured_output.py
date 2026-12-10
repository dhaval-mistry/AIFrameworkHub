"""Validate CrewAI structured research output using Pydantic."""

from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai import Agent, Crew, Process, Task
from crewai.project.json_loader import load_json_crew_project

from projects.stock_picker.config import StockPickerSettings
from shared.providers.aws.auth import check_aws_authentication

settings = StockPickerSettings.from_environment()

from projects.stock_picker.models.company import CompanyDiscoveryResult

# Load the existing Stock Picker configuration.
project = load_json_crew_project(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")

# Reuse the actual Company Finder agent.
agent_config = dict(project.agents["trending_company_finder"].kwargs)

agent_config["verbose"] = settings.verbose
agent_config["max_iter"] = settings.discovery_max_iter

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
    verbose=settings.verbose,
    memory=False,
    planning=False,
)

check_aws_authentication()
result = crew.kickoff(
    inputs={
        "industry": "Semiconductors",
        "current_date": research_today().isoformat(),
    }
)

# Inspect the structured result instead of raw text.
structured_output = result.tasks_output[0].pydantic

if structured_output is None:
    raise RuntimeError("CrewAI did not produce a Pydantic output.")

print("\n--- Structured Output ---")
print(structured_output.model_dump_json(indent=2))

print("\n--- Python Object Validation ---")
print("Type:", type(structured_output).__name__)
print("Companies:", len(structured_output.companies))

for company in structured_output.companies:
    print(company.ticker, company.company_name, "Sources:", len(company.sources))

print("\n--- Token Usage ---")
print(crew.usage_metrics)
