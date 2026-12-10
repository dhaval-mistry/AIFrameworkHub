"""Validate autonomous web search using CrewAI and DeepSeek."""

from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment

# Load AWS and LLM configuration before initializing CrewAI.
load_environment()

from crewai import Agent, Crew, Process, Task
from crewai.project.json_loader import load_json_crew_project

from projects.stock_picker.config import StockPickerSettings
from shared.providers.aws.auth import check_aws_authentication

settings = StockPickerSettings.from_environment()

# Load our existing project configuration.
project = load_json_crew_project(REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc")

# Reuse the actual agent configuration rather than
# creating a separate agent for testing.
agent_config = dict(project.agents["trending_company_finder"].kwargs)

# Enable detailed logging and limit iterations for this test.
agent_config["verbose"] = settings.verbose
agent_config["max_iter"] = settings.discovery_max_iter

agent = Agent(**agent_config)

task = Task(
    description=(
        "Today's date is {current_date}. "
        "Use the AWS Web Search tool to find NVIDIA's latest "
        "quarterly financial results available as of today. "
        "Prioritize NVIDIA's official investor relations website. "
        "Compare reporting periods across all retrieved results. "
        "Never select an older financial report when a newer "
        "official report is available. "
        "Verify the reporting period, publication date, "
        "quarterly revenue and year-over-year revenue growth. "
        "If the latest reporting period cannot be verified, "
        "explicitly disclose that limitation. "
        "Do not rely on your internal knowledge."
    ),
    expected_output=(
        "Company name, ticker symbol, reporting period, "
        "revenue, year-over-year growth and source URL. "
        "Clearly identify any unverified information."
    ),
    agent=agent,
)

# Use a single-agent sequential crew to isolate tool calling.
# This does not change our main hierarchical configuration.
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

print("\n--- Final Result ---")
print(result.raw)

print("\n--- Token Usage ---")
print(crew.usage_metrics)
