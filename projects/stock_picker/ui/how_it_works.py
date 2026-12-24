"""The facts on Stock Lens's "How it works" page. portal/blueprint.py draws it.

Keep this in step with crew.jsonc and the project README. It is public: describe
the design only, never addresses, accounts or settings from the server.
"""

from portal.blueprint import Blueprint, Step

BLUEPRINT = Blueprint(
    project="Stock Lens",
    room_url="/stock-picker",
    summary=(
        "You enter one stock ticker. Five agents research the company, and Python "
        "scores it from the evidence. For learning only, not investment advice."
    ),
    pattern="Multi-agent system: 5 agents, 3 work at the same time",
    team="CrewAI team",
    steps=(
        Step("Gradio page", "code", "Takes one ticker"),
        Step(
            "1. Discovery agent",
            "agent",
            "Confirms the company",
            service="DeepSeek + web search",
            service_note="Bedrock and AgentCore",
            role=(
                "Confirms the name, ticker, exchange and industry from sources. "
                "It never swaps in another company."
            ),
        ),
        Step(
            "3 agents work at the same time",
            "agent",
            service="DeepSeek + web search",
            service_note="Each agent searches alone",
            together=(
                Step(
                    "2. Finance",
                    "agent",
                    "Numbers",
                    role="Finds revenue, growth, margins, debt, cash and valuation.",
                ),
                Step(
                    "3. Market",
                    "agent",
                    "News",
                    role="Finds the outlook, recent news, competitors and advantages.",
                ),
                Step(
                    "4. Risk",
                    "agent",
                    "Risks",
                    role="Looks for what could go wrong, from debt to regulation.",
                ),
            ),
        ),
        Step("Python scoring", "code", "Scores the approved facts"),
        Step(
            "5. Stock Picker agent",
            "agent",
            "Judges, then writes",
            service="DeepSeek V3.2",
            service_note="AI model on Amazon Bedrock",
            role=(
                "Judges competitive advantage and risk, then writes the report text. "
                "It never searches."
            ),
        ),
        Step("Report builder", "code", "Adds numbers and sources"),
    ),
    parts_title="What each agent is responsible for",
    teamwork=(
        "How they work together: the agents do not chat with each other. CrewAI runs "
        "them in a fixed order, and Python checks each result before it is passed on. "
        "The three research agents must all finish before scoring starts."
    ),
    result="Your report",
    result_note="With score and sources",
    note="1 ticker = up to 24 AI calls + 12 web searches",
    materials=(
        ("CrewAI", "Runs the five agents and their tasks."),
        ("Amazon Bedrock", "Gives access to DeepSeek V3.2, the AI model."),
        ("Bedrock AgentCore", "Searches the web."),
        ("Pydantic", "Checks that each AI answer has the right shape."),
        ("Python", "Checks the evidence, scores the company and builds the report."),
        ("Gradio", "Builds this website, all in Python."),
    ),
    decisions=(
        (
            "Python does the scoring",
            "The same facts always give the same category scores. AI adds two judgments.",
        ),
        (
            "Facts need evidence",
            "Each fact must point to a page that was really found, or it is set aside.",
        ),
        (
            "It can still be wrong",
            "Sources can be old or mistaken, so check important facts yourself.",
        ),
    ),
    code_url="https://github.com/dhaval-mistry/AIFrameworkHub/tree/main/projects/stock_picker",
    sheet="SL-01",
    date="December 2026",
)
