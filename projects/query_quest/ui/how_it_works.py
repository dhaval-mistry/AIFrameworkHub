"""The facts on QueryQuest's "How it works" page. portal/blueprint.py draws it.

Keep this in step with workflow.py and docs/DESIGN.md. It is public: describe
the design only, never addresses, accounts or settings from the server.
"""

from portal.blueprint import Blueprint, Step

BLUEPRINT = Blueprint(
    project="QueryQuest",
    room_url="/query-quest",
    summary=(
        "You ask a question. Three agents plan the research, search the web and "
        "write a short report with links to its sources."
    ),
    pattern="Multi-agent system: 3 agents, one job each",
    parts_title="What each agent is responsible for",
    teamwork=(
        "How they work together: the agents do not chat with each other. Python "
        "passes the result of one agent to the next, always in the same order."
    ),
    steps=(
        Step("Gradio page", "code", "Takes your question"),
        Step(
            "1. Planner agent",
            "agent",
            "Chooses what to search for",
            service="Claude Sonnet 4.6",
            service_note="AI model on Amazon Bedrock",
            role="Turns your question into five web searches. It never answers the question.",
        ),
        Step(
            "2. Search agent",
            "agent",
            "Collects pages as evidence",
            service="AgentCore web search",
            service_note="Finds public web pages",
            role=(
                "Runs the first two searches, removes repeats and numbers each page. "
                "It calls web search, not an AI model."
            ),
        ),
        Step(
            "3. Writer agent",
            "agent",
            "Writes only from the evidence",
            service="Claude Sonnet 4.6",
            service_note="The same AI model",
            role=(
                "Writes the report from the numbered pages only, with a source number "
                "for every paragraph. It never searches."
            ),
        ),
        Step("Source check", "code", "Rejects unknown sources"),
    ),
    result="Your report",
    result_note="With source links",
    note="1 question = usually 2 AI calls + 2 web searches",
    materials=(
        ("Python", "Runs the agents in a fixed order. No agent framework."),
        ("Amazon Bedrock", "Gives access to Claude Sonnet 4.6, the AI model."),
        ("Bedrock AgentCore", "Searches the web."),
        ("boto3", "Lets Python call the model on AWS."),
        ("Pydantic", "Checks that each AI answer has the right shape."),
        ("Gradio", "Builds this website, all in Python."),
    ),
    decisions=(
        (
            "No agent framework",
            "Three agents in a fixed order are easy to follow in plain Python.",
        ),
        (
            "Two of five searches run",
            "This keeps each report quick and low in cost, but it covers less.",
        ),
        (
            "Sources are checked by code",
            "Each source exists, but check that it supports the claim.",
        ),
    ),
    code_url="https://github.com/dhaval-mistry/AIFrameworkHub/tree/main/projects/query_quest",
    sheet="QQ-01",
    date="December 2026",
)
