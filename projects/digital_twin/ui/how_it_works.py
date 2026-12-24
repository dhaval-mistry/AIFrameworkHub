"""The facts on Digital Twin's "How it works" page. portal/blueprint.py draws it.

Keep this in step with chat_service.py and docs/DESIGN.md. It is public: describe
the design only, never addresses, accounts or settings from the server.
"""

from portal.blueprint import Blueprint, Step

BLUEPRINT = Blueprint(
    project="Digital Twin",
    room_url="/digital-twin",
    summary=(
        "You chat with an AI version of Dhaval. It looks things up in his own "
        "notes, articles and projects first, then answers."
    ),
    pattern="RAG: one assistant that looks things up before it answers",
    steps=(
        Step("Gradio chat", "code", "Takes your question"),
        Step(
            "1. Find the right notes",
            "code",
            "Compares meaning, not just words",
            service="Amazon Titan",
            service_note="Turns text into numbers",
            role=(
                "Python compares your question with every saved passage and keeps "
                "up to six close matches."
            ),
        ),
        Step(
            "2. AI assistant",
            "assistant",
            "Answers from those notes",
            service="GPT-OSS 20B",
            service_note="AI model on Amazon Bedrock",
            role=(
                "Reads the question and the matching passages, then writes the answer. "
                "It is told never to invent experience."
            ),
        ),
    ),
    parts_title="What each part is responsible for",
    teamwork=(
        "Prepared beforehand: Dhaval's notes, Medium articles, YouTube videos and "
        "GitHub projects are cut into short passages and saved in one small file."
    ),
    result="Your answer",
    result_note="In the chat",
    note="1 question = 1 search of the notes + usually 1 AI call",
    materials=(
        ("Python", "Runs the search and the chat. No agent framework."),
        ("Amazon Titan", "Turns text into numbers, so similar meanings can be found."),
        ("Amazon Bedrock", "Gives access to Titan and GPT-OSS 20B."),
        ("OpenAI SDK", "Lets Python talk to the chat model on Bedrock."),
        ("NumPy", "Compares the numbers to find the closest passages."),
        ("Gradio", "Builds this website, all in Python."),
    ),
    decisions=(
        (
            "Search before answering",
            "The model answers from facts about Dhaval, not from guesses.",
        ),
        (
            "One small file, no database",
            "A few hundred passages do not need a database.",
        ),
        (
            "It can still be wrong",
            "A close match is not always the right one, so check important details.",
        ),
    ),
    code_url="https://github.com/dhaval-mistry/AIFrameworkHub/tree/main/projects/digital_twin",
    sheet="DT-01",
    date="December 2026",
)
